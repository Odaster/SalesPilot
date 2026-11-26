"""Чтение таблиц DWH из контейнера Trino в pandas.

Скрипт запускается на хосте, рядом с docker-compose.yml.
Trino опубликован как localhost:8085 (внутри сети контейнеров это trino:8080).

    pip install -r requirements-forecast.txt
    python forecast/extract_dwh.py
    python forecast/extract_dwh.py --table realisation --limit 20

В ноутбуке или в своём ML-скрипте:

    from forecast.extract_dwh import load_table, read_sql

    sales = load_table("realisation")
    demand = load_table("requests")
    production = load_table("production")
"""

from __future__ import annotations

import argparse
import os
from decimal import Decimal
from pathlib import Path

import pandas as pd
from trino.dbapi import connect

HOST = os.environ.get("TRINO_HOST", "localhost")
PORT = int(os.environ.get("TRINO_PORT", "8085"))
USER = os.environ.get("TRINO_USER", "salespilot")
CATALOG = os.environ.get("TRINO_CATALOG", "iceberg")
SCHEMA = os.environ.get("TRINO_SCHEMA", "db")

# source_file и load_date в выгрузку не входят: это служебные поля загрузки.
TABLES = {
    "realisation": (
        "client",
        "date",
        "code_gp",
        "nomenclature",
        "country_of_execition",
        "currency",
        "amount_in_units",
        "price_per_package",
    ),
    "requests": (
        "counteragent",
        "date",
        "code_gp",
        "nomenclature",
        "country_of_execution",
        "currency",
        "declared_or_requested",
        "calculated_package_price",
    ),
    "production": (
        "date",
        "code_gp",
        "nomenclature",
        "country_of_execution",
        "currency",
        "price",
        "amount",
    ),
    "exchange_rates": (
        "currency",
        "base_currency",
        "course_date",
        "course_numerator",
        "course_denominator",
        "course_per_unit",
        "amount_of_records",
    ),
}


def _table_name(name: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{name}"


def connect_trino():
    """Подключение к Trino с хоста. Пароля у локального контейнера нет."""
    return connect(
        host=HOST,
        port=PORT,
        user=USER,
        catalog=CATALOG,
        schema=SCHEMA,
        http_scheme="http",
        source="salespilot-forecast",
    )


def read_sql(sql: str) -> pd.DataFrame:
    """Выполнить один SELECT и вернуть DataFrame.

    Decimal из Iceberg переводится в float, чтобы дальше его брал sklearn/pandas.
    """
    statement = sql.strip().rstrip(";")
    with connect_trino() as conn:
        cursor = conn.cursor()
        cursor.execute(statement)
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
    frame = pd.DataFrame(rows, columns=columns)
    return _decimals_to_float(frame)


def load_table(name: str, limit: int | None = None) -> pd.DataFrame:
    """Прочитать одну из таблиц: realisation, requests, production, exchange_rates."""
    if name not in TABLES:
        known = ", ".join(TABLES)
        raise KeyError(f"Неизвестная таблица {name!r}. Доступны: {known}")
    columns = ", ".join(TABLES[name])
    sql = f"select {columns} from {_table_name(name)}"
    if limit is not None:
        sql = f"{sql} limit {int(limit)}"
    return read_sql(sql)


def load_all(limit: int | None = None) -> dict[str, pd.DataFrame]:
    return {name: load_table(name, limit=limit) for name in TABLES}


def _decimals_to_float(frame: pd.DataFrame) -> pd.DataFrame:
    converted = frame.copy()
    for column in converted.columns:
        if converted[column].dtype != object:
            continue
        sample = next((value for value in converted[column] if value is not None), None)
        if isinstance(sample, Decimal):
            converted[column] = converted[column].map(
                lambda value: float(value) if isinstance(value, Decimal) else value
            )
    return converted


def _write(frame: pd.DataFrame, path: Path) -> None:
    if path.suffix == ".csv":
        # BOM нужен Excel и PowerShell на русской Windows: без него UTF-8 читается как CP1251.
        frame.to_csv(path, index=False, encoding="utf-8-sig")
        return
    frame.to_parquet(path, index=False)


def _free_path(path: Path) -> Path:
    for index in range(1, 100):
        marker = ".new" if index == 1 else f".new{index}"
        candidate = path.with_name(f"{path.stem}{marker}{path.suffix}")
        if not candidate.exists():
            return candidate
    return path.with_name(f"{path.stem}.new{path.suffix}")


def _save(frame: pd.DataFrame, path: Path) -> Path:
    """Записать таблицу. Если целевой файл открыт в Excel, сохранить копию рядом."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.stem}.writing{path.suffix}")
    _write(frame, temporary)
    try:
        temporary.replace(path)
    except PermissionError:
        fallback = _free_path(path)
        temporary.replace(fallback)
        print(
            f"  не смог перезаписать {path}: файл открыт в другой программе, обычно в Excel. "
            f"Закройте его и запустите выгрузку ещё раз. Данные записал в {fallback}"
        )
        return fallback
    return path


def _text_sample(frame: pd.DataFrame) -> str:
    for column in ("nomenclature", "client", "counteragent", "source_file", "country_of_execition", "country_of_execution"):
        if column not in frame.columns or frame.empty:
            continue
        value = next((item for item in frame[column] if isinstance(item, str) and item.strip()), None)
        if value:
            return f"{column}={value}"
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Выгрузить таблицы DWH из Trino в файлы.")
    parser.add_argument(
        "--table",
        choices=sorted(TABLES),
        help="Одна таблица. Без флага выгружаются все четыре.",
    )
    parser.add_argument("--limit", type=int, default=None, help="Ограничить число строк, для проверки связи.")
    parser.add_argument(
        "--out-dir",
        default="forecast/out",
        help="Куда писать parquet. По умолчанию forecast/out.",
    )
    parser.add_argument("--format", choices=("parquet", "csv"), default="parquet")
    args = parser.parse_args()

    names = [args.table] if args.table else list(TABLES)
    out_dir = Path(args.out_dir)
    print(f"Trino {HOST}:{PORT}, каталог {CATALOG}.{SCHEMA}, пользователь {USER}")
    for name in names:
        frame = load_table(name, limit=args.limit)
        target = out_dir / f"{name}.{args.format}"
        saved = _save(frame, target)
        print(f"{name}: {len(frame)} строк, {len(frame.columns)} колонок -> {saved}")
        print("  " + ", ".join(frame.columns))
        sample = _text_sample(frame)
        if sample:
            print(f"  пример: {sample}")


if __name__ == "__main__":
    main()
