"""Таблицы DWH и то, как из них считаются сумма и количество."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    expression: str


@dataclass(frozen=True)
class Series:
    key: str
    label: str
    trino: str
    date_column: str
    nomenclature: str | None
    qty: str | None
    price: str | None
    forecast: bool
    columns: tuple[Column, ...]


def _col(key: str, label: str, expression: str | None = None) -> Column:
    return Column(key, label, expression or key)


SOURCE = _col("source", "Источник", "source")

SALES = Series(
    key="sales",
    label="Продажи",
    trino="realisation",
    date_column="date",
    nomenclature="nomenclature",
    qty="amount_in_units",
    price="price_per_package",
    forecast=True,
    columns=(
        _col("client", "Клиент"),
        _col("date", "Дата"),
        _col("code_gp", "Код ГП"),
        _col("nomenclature", "Номенклатура"),
        _col("country_of_execution", "Страна исполнения"),
        _col("currency", "Валюта"),
        _col("amount_in_units", "Количество"),
        _col("price_per_package", "Цена упаковки"),
        SOURCE,
    ),
)

REQUESTS = Series(
    key="requests",
    label="Заявки",
    trino="requests",
    date_column="date",
    nomenclature="nomenclature",
    qty="declared_or_requested",
    price="calculated_package_price",
    forecast=True,
    columns=(
        _col("counteragent", "Контрагент"),
        _col("date", "Дата"),
        _col("code_gp", "Код ГП"),
        _col("nomenclature", "Номенклатура"),
        _col("country_of_execution", "Страна исполнения"),
        _col("currency", "Валюта"),
        _col("declared_or_requested", "Заявлено"),
        _col("calculated_package_price", "Расчётная цена упаковки"),
        SOURCE,
    ),
)

PRODUCTION = Series(
    key="production",
    label="Производство",
    trino="production",
    date_column="date",
    nomenclature="nomenclature",
    qty="amount",
    price="price",
    forecast=True,
    columns=(
        _col("date", "Дата"),
        _col("code_gp", "Код ГП"),
        _col("nomenclature", "Номенклатура"),
        _col("country_of_execution", "Страна исполнения"),
        _col("currency", "Валюта"),
        _col("price", "Цена"),
        _col("amount", "Количество"),
        SOURCE,
    ),
)

RATES = Series(
    key="rates",
    label="Курсы валют",
    trino="exchange_rates",
    date_column="course_date",
    nomenclature=None,
    qty=None,
    price=None,
    forecast=False,
    columns=(
        _col("currency", "Валюта"),
        _col("base_currency", "Базовая валюта"),
        _col("course_date", "Дата курса"),
        _col("course_numerator", "Числитель"),
        _col("course_denominator", "Знаменатель"),
        _col("course_per_unit", "Курс за единицу"),
        _col("amount_of_records", "Число записей"),
        SOURCE,
    ),
)

SERIES = {
    SALES.key: SALES,
    REQUESTS.key: REQUESTS,
    PRODUCTION.key: PRODUCTION,
    RATES.key: RATES,
}

FORECAST_SERIES = (SALES.key, REQUESTS.key, PRODUCTION.key)
SOURCE_FLOOR = {"asufp": "2018-01-01", "onec": "2025-09-01"}
SOURCE_LABEL = {"asufp": "АСУФП", "onec": "1С"}
# Коды, которые пишут загрузчики load_*_dwh.py в колонку source_system.
SOURCE_CODES = {
    "asufp": ("ASYFP", "ASUFP", "АСУФП"),
    "onec": ("1C", "1С"),
}
ROLES = ("sales", "admin", "superadmin")
ROLE_LABEL = {
    "sales": "Отдел продаж",
    "admin": "Администратор",
    "superadmin": "Суперадмин",
}


def tables_for(role: str) -> list[str]:
    if role == "sales":
        return list(FORECAST_SERIES)
    return list(SERIES)


def can_forecast(role: str) -> bool:
    return role in ROLES


def can_edit_data(role: str) -> bool:
    return role in ("admin", "superadmin")


def can_sql(role: str) -> bool:
    return role == "superadmin"


def can_train(role: str) -> bool:
    return role == "superadmin"


def can_manage_users(role: str) -> bool:
    return role == "superadmin"
