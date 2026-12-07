"""Чтение Iceberg через Trino. Имена колонок только из каталога приложения."""

from __future__ import annotations

import os
import re
from datetime import date, datetime
from decimal import Decimal
from threading import Lock

from trino.dbapi import connect
from trino.exceptions import TrinoUserError

from catalog import SOURCE_CODES, SOURCE_LABEL, SERIES, Series

HOST = os.environ.get("TRINO_HOST", "trino")
PORT = int(os.environ.get("TRINO_PORT", "8080"))
USER = os.environ.get("TRINO_USER", "salespilot")
CATALOG = os.environ.get("TRINO_CATALOG", "iceberg")
SCHEMA = os.environ.get("TRINO_SCHEMA", "db")

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_columns: dict[str, set[str]] = {}
_lock = Lock()


class TrinoUnavailable(RuntimeError):
    pass


def _connection():
    try:
        return connect(
            host=HOST,
            port=PORT,
            user=USER,
            catalog=CATALOG,
            schema=SCHEMA,
            http_scheme="http",
            source="salespilot",
            request_timeout=60,
        )
    except Exception as exc:
        raise TrinoUnavailable("Нет соединения с Trino. Проверьте, что контейнер trino запущен.") from exc


def query(sql: str, params: list | None = None) -> list[dict]:
    try:
        with _connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params or None)
            if cursor.description is None:
                return []
            names = [item[0] for item in cursor.description]
            return [{names[index]: _jsonable(value) for index, value in enumerate(row)} for row in cursor.fetchall()]
    except TrinoUnavailable:
        raise
    except TrinoUserError as exc:
        raise ValueError(exc.message or "Trino отклонил запрос.") from exc
    except Exception as exc:
        message = str(exc)
        if "Connection" in message or "timed out" in message or "refused" in message or "Name or service not known" in message:
            raise TrinoUnavailable("Нет соединения с Trino. Проверьте, что контейнер trino запущен.") from exc
        raise


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


# АСУФП пишет белорусский рубль кодом BYR. Цена упаковки при этом в нынешнем рубле, не в старом до 2016 года.
# Курса на BYR в exchange_rates нет, поэтому без этой подстановки месяц документа в график не попадает.
LOCAL_CURRENCY = ("BYN", "BYR")


def _local_currency(alias: str) -> str:
    codes = ", ".join(f"'{code}'" for code in LOCAL_CURRENCY)
    return f"{alias}.currency in ({codes})"


def _foreign_currency(alias: str) -> str:
    codes = ", ".join(f"'{code}'" for code in LOCAL_CURRENCY)
    return f"{alias}.currency not in ({codes})"


def _select_column_names(sql: str) -> set[str]:
    """Имена из описания курсора. LIMIT 0 не возвращает строк, но колонки в нём те же, что у SELECT *."""
    try:
        with _connection() as conn:
            cursor = conn.cursor()
            cursor.execute(sql)
            description = cursor.description or []
    except TrinoUnavailable:
        raise
    except TrinoUserError as exc:
        raise ValueError(exc.message or "Trino отклонил запрос.") from exc
    except Exception as exc:
        message = str(exc)
        if "Connection" in message or "timed out" in message or "refused" in message or "Name or service not known" in message:
            raise TrinoUnavailable("Нет соединения с Trino. Проверьте, что контейнер trino запущен.") from exc
        raise
    return {str(item[0]) for item in description if item and item[0]}


def table_columns(series: Series) -> set[str]:
    """Колонки как у SELECT * в Trino. information_schema у Iceberg часть из них не показывает."""
    with _lock:
        cached = _columns.get(series.trino)
        if cached is not None:
            return cached
    found = _select_column_names(f"select * from {CATALOG}.{SCHEMA}.{series.trino} limit 0")
    with _lock:
        _columns[series.trino] = found
    return found


def clear_column_cache() -> None:
    with _lock:
        _columns.clear()


def source_clause(series: Series, source: str, alias: str, columns: set[str]) -> str:
    """Источник — ключ source_system, который пишет загрузчик из --source. Дата документа источник не выбирает."""
    if source not in SOURCE_CODES:
        raise ValueError("Источник должен быть 1С или АСУФП.")
    physical = _physical_column("source_system", columns)
    if physical is None:
        return "1 = 0"
    codes = ", ".join(f"'{code}'" for code in SOURCE_CODES[source])
    return f"{alias}.{_quote(physical)} in ({codes})"


def source_mode(columns: set[str]) -> str:
    return "column" if _physical_column("source_system", columns) else "missing"


def bounds(series: Series, source: str) -> dict:
    columns = table_columns(series)
    clause = source_clause(series, source, "t", columns)
    rows = query(
        f"""
        select min(date(t.{series.date_column})) as min_date,
               max(date(t.{series.date_column})) as max_date
        from {CATALOG}.{SCHEMA}.{series.trino} as t
        where {clause}
        """
    )
    row = rows[0] if rows else {}
    min_date = row.get("min_date")
    return {
        "min_date": "2018-01-01" if min_date is None else str(min_date)[:10],
        "max_date": None if row.get("max_date") is None else str(row["max_date"])[:10],
        "source_mode": source_mode(columns),
    }


def country_quantity(series: Series, source: str, start: date, end: date) -> list[dict]:
    """Количество и сумма в BYN по стране и номенклатуре. Страна без названия — «Не указана».

    Нет курса на день валюты — строка не входит ни в количество, ни в сумму.
    """
    if not series.forecast or not series.qty or not series.price or not series.nomenclature:
        raise ValueError("По этой таблице разрез по странам не строится.")
    columns = table_columns(series)
    clause = source_clause(series, source, "r", columns)
    rates = source_clause(SERIES["rates"], source, "e", table_columns(SERIES["rates"]))
    country = "cast(null as varchar)"
    for name in ("country_of_execution", "country_of_execition"):
        if name in columns:
            country = f"cast(r.{name} as varchar)"
            break
    start_sql, end_sql = _dates(start, end)
    rows = query(
        f"""
        with rates as (
            select
                e.currency,
                date(e.course_date) as course_date,
                max(try_cast(e.course_per_unit as double)) as course_per_unit
            from {CATALOG}.{SCHEMA}.exchange_rates as e
            where {rates}
            group by 1, 2
        )
        select
            coalesce(nullif(trim({country}), ''), 'Не указана') as country,
            cast(r.{series.nomenclature} as varchar) as nomenclature,
            sum(try_cast(r.{series.qty} as double)) as qty,
            sum(
                try_cast(r.{series.price} as double) * try_cast(r.{series.qty} as double) *
                case when {_local_currency("r")} then 1.0 else rates.course_per_unit end
            ) as total_byn
        from {CATALOG}.{SCHEMA}.{series.trino} as r
        left join rates
            on {_foreign_currency("r")}
            and date(r.{series.date_column}) = rates.course_date
            and r.currency = rates.currency
        where {clause}
          and r.{series.nomenclature} is not null
          and date(r.{series.date_column}) >= date '{start_sql}'
          and date(r.{series.date_column}) <= date '{end_sql}'
          and ({_local_currency("r")} or rates.course_per_unit is not null)
        group by 1, 2
        order by 1, 3 desc
        """
    )
    return [
        {
            "country": row["country"],
            "nomenclature": row["nomenclature"],
            "qty": float(row["qty"] or 0),
            "total_byn": float(row["total_byn"] or 0),
        }
        for row in rows
        if row.get("nomenclature")
    ]


def search_nomenclature(series: Series, source: str, text: str) -> list[dict]:
    if not series.nomenclature:
        return []
    columns = table_columns(series)
    clause = source_clause(series, source, "t", columns)
    needle = text.strip().lower()
    params: list = []
    extra = ""
    if needle:
        extra = f" and lower(cast(t.{series.nomenclature} as varchar)) like ?"
        params.append(f"%{needle}%")
    rows = query(
        f"""
        select cast(t.{series.nomenclature} as varchar) as name, count(*) as rows
        from {CATALOG}.{SCHEMA}.{series.trino} as t
        where {clause} and t.{series.nomenclature} is not null {extra}
        group by 1
        order by rows desc, name
        limit 20
        """,
        params,
    )
    return [{"name": row["name"], "rows": int(row["rows"])} for row in rows if row.get("name")]


def monthly(series: Series, source: str, nomenclature: str | None) -> list[dict]:
    if not series.forecast or series.qty is None or series.price is None:
        raise ValueError("По этой таблице прогноз не строится.")
    columns = table_columns(series)
    fact = source_clause(series, source, "r", columns)
    rates = source_clause(SERIES["rates"], source, "e", table_columns(SERIES["rates"]))
    params: list = []
    name_sql = ""
    if nomenclature:
        name_sql = " and r.nomenclature = ?"
        params.append(nomenclature)
    rows = query(
        f"""
        with rates as (
            select
                e.currency,
                date(e.course_date) as course_date,
                max(try_cast(e.course_per_unit as decimal(18, 8))) as course_per_unit
            from {CATALOG}.{SCHEMA}.exchange_rates as e
            where {rates}
            group by 1, 2
        ),
        lines as (
            select
                date_trunc('month', cast(r.{series.date_column} as date)) as month,
                try_cast(r.{series.qty} as decimal(18, 3)) as qty,
                try_cast(r.{series.price} as decimal(18, 4)) as price,
                case
                    when {_local_currency("r")} then cast(1 as decimal(18, 8))
                    else rates.course_per_unit
                end as rate
            from {CATALOG}.{SCHEMA}.{series.trino} as r
            left join rates
                on {_foreign_currency("r")}
                and date(r.{series.date_column}) = rates.course_date
                and r.currency = rates.currency
            where {fact}{name_sql}
        )
        select
            cast(month as date) as month,
            cast(sum(qty) as double) as qty,
            cast(sum(price * qty * rate) as double) as total_byn
        from lines
        where qty is not null and price is not null and rate is not null
        group by 1
        order by 1
        """,
        params,
    )
    return rows


def run_select(sql: str) -> dict:
    rows = query(sql)
    if not rows:
        return {"columns": [], "rows": []}
    return {"columns": list(rows[0].keys()), "rows": rows}


def literal_source(series: Series, source: str, columns: set[str]) -> str:
    physical = _physical_column("source_system", columns)
    if physical is not None:
        return f"cast(t.{_quote(physical)} as varchar) as source"
    return f"'{SOURCE_LABEL[source]}' as source"


def preview_with_source(series: Series, source: str, start: date, end: date, keys: list[str]) -> dict:
    columns = table_columns(series)
    selected_keys = keys or [item.key for item in series.columns]
    known = {item.key: item for item in series.columns}
    date_name = _physical_column(series.date_column, columns)
    if date_name is None:
        raise ValueError(f"В DWH нет колонки {series.date_column}.")
    parts = []
    headers = []
    missing = []
    for key in selected_keys:
        column = known.get(key)
        if column is None:
            raise ValueError(f"Колонка «{key}» в этой таблице недоступна.")
        if column.key == "source":
            headers.append({"key": column.key, "label": column.label})
            parts.append(literal_source(series, source, columns))
            continue
        physical = _physical_column(column.key, columns)
        if physical is None:
            missing.append({"key": column.key, "label": column.label})
            continue
        headers.append({"key": column.key, "label": column.label})
        parts.append(f"t.{_quote(physical)} as {_quote(column.key)}")
    if not parts:
        raise ValueError("В этой таблице нет выбранных колонок.")
    clause = source_clause(series, source, "t", columns)
    start_sql, end_sql = _dates(start, end)
    quoted_date = _quote(date_name)
    rows = query(
        f"""
        select {", ".join(parts)}
        from {CATALOG}.{SCHEMA}.{series.trino} as t
        where {clause}
          and date(t.{quoted_date}) >= date '{start_sql}'
          and date(t.{quoted_date}) <= date '{end_sql}'
        order by t.{quoted_date} desc
        limit 500
        """
    )
    return {"columns": headers, "rows": rows, "missing": missing, "source_mode": source_mode(columns)}


COLUMN_ALIASES = {
    "country_of_execution": "country_of_execition",
    "country_of_execition": "country_of_execution",
    "counteragent": "client",
}


def _physical_column(key: str, columns: set[str]) -> str | None:
    """Имя колонки в Trino. Нет колонки — None, а не ошибка всей выборки."""
    folded = {name.lower(): name for name in columns}
    if key.lower() in folded:
        return folded[key.lower()]
    alternate = COLUMN_ALIASES.get(key)
    if alternate and alternate.lower() in folded:
        return folded[alternate.lower()]
    return None


def document_rows(series: Series, source: str, start: date, end: date, nomenclature: str | None, limit: int = 250000) -> dict:
    """Строки документов за период. На них учатся регрессии из Final.py."""
    if series.qty is None or series.price is None:
        raise ValueError("По этой таблице строки для обучения не собираются.")
    columns = table_columns(series)
    fact = source_clause(series, source, "r", columns)
    rates = source_clause(SERIES["rates"], source, "e", table_columns(SERIES["rates"]))
    start_sql, end_sql = _dates(start, end)
    country = "cast(null as varchar)"
    for name in ("country_of_execution", "country_of_execition"):
        if name in columns:
            country = f"cast(r.{name} as varchar)"
            break
    params: list = []
    name_sql = ""
    if nomenclature and series.nomenclature and series.nomenclature in columns:
        name_sql = f" and r.{series.nomenclature} = ?"
        params.append(nomenclature)
    rows = query(
        f"""
        with rates as (
            select
                e.currency,
                date(e.course_date) as course_date,
                max(try_cast(e.course_per_unit as double)) as course_per_unit
            from {CATALOG}.{SCHEMA}.exchange_rates as e
            where {rates}
            group by 1, 2
        )
        select
            cast(r.{series.date_column} as date) as doc_date,
            year(r.{series.date_column}) as year,
            month(r.{series.date_column}) as month,
            try_cast(r.code_gp as integer) as code_gp,
            cast(r.currency as varchar) as currency,
            {country} as country,
            try_cast(r.{series.qty} as double) as qty,
            try_cast(r.{series.price} as double) * try_cast(r.{series.qty} as double) *
                case
                    when {_local_currency("r")} then 1.0
                    else rates.course_per_unit
                end as line_byn
        from {CATALOG}.{SCHEMA}.{series.trino} as r
        left join rates
            on {_foreign_currency("r")}
            and date(r.{series.date_column}) = rates.course_date
            and r.currency = rates.currency
        where {fact}{name_sql}
          and date(r.{series.date_column}) >= date '{start_sql}'
          and date(r.{series.date_column}) <= date '{end_sql}'
        order by r.{series.date_column} desc
        limit {int(limit)}
        """,
        params,
    )
    return {"rows": rows, "truncated": len(rows) >= limit, "source_mode": source_mode(columns)}


def _dates(start: date, end: date) -> tuple[str, str]:
    if end < start:
        raise ValueError("Конец периода раньше начала.")
    return start.isoformat(), end.isoformat()


def _jsonable(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value
