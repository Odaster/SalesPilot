"""Пользователи и журнал обучения. Пароль домена сюда не пишется."""

from __future__ import annotations

import os
from datetime import datetime

import psycopg
from psycopg.rows import dict_row

from catalog import ROLES

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://salespilot:salespilot_password@127.0.0.1:5432/salespilot",
)

SEED = (
    ("planner@company.local", "sales"),
    ("warehouse@company.local", "sales"),
    ("analyst@company.local", "admin"),
    ("owner@company.local", "superadmin"),
)

SCHEMA = """
create table if not exists app_user (
    id bigint generated always as identity primary key,
    login text not null,
    role text not null,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint app_user_login_unique unique (login),
    constraint app_user_login_domain check (login = lower(login) and login like '%_@%._%'),
    constraint app_user_role_known check (role in ('sales', 'admin', 'superadmin'))
);
create index if not exists app_user_active_idx on app_user (active);
create table if not exists forecast_run (
    id bigint generated always as identity primary key,
    series text not null,
    source text not null,
    model text not null,
    mape_sum double precision,
    mape_qty double precision,
    trained_at timestamptz not null default now()
);
alter table forecast_run add column if not exists mae_sum double precision;
alter table forecast_run add column if not exists mae_qty double precision;
alter table forecast_run add column if not exists rmse_sum double precision;
alter table forecast_run add column if not exists rmse_qty double precision;
alter table forecast_run add column if not exists r2_sum double precision;
alter table forecast_run add column if not exists r2_qty double precision;
alter table forecast_run add column if not exists mape_country_sum double precision;
alter table forecast_run add column if not exists mape_country_qty double precision;
"""


def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db() -> None:
    with connect() as conn:
        for statement in SCHEMA.split(";"):
            sql = statement.strip()
            if sql:
                conn.execute(sql)
        for login, role in SEED:
            conn.execute(
                "insert into app_user (login, role) values (%s, %s) on conflict (login) do nothing",
                (login, role),
            )
        conn.commit()


def valid_login(login: str) -> str:
    text = login.strip().lower()
    if "@" not in text or "." not in text.split("@", 1)[1] or text.startswith("@"):
        raise ValueError("Нужна доменная учётная запись вида user@company.local.")
    if any(char.isspace() for char in text):
        raise ValueError("В учётной записи не должно быть пробелов.")
    return text


def valid_role(role: str) -> str:
    if role not in ROLES:
        raise ValueError("Неизвестная роль.")
    return role


def find_user(login: str) -> dict | None:
    with connect() as conn:
        return conn.execute("select login, role, active from app_user where login = %s", (login,)).fetchone()


def list_users() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "select login, role, active, created_at, updated_at from app_user order by login"
        ).fetchall()
    return [_user_out(row) for row in rows]


def add_user(login: str, role: str) -> dict:
    login = valid_login(login)
    role = valid_role(role)
    with connect() as conn:
        existing = conn.execute("select login from app_user where login = %s", (login,)).fetchone()
        if existing:
            raise ValueError("Эта учётная запись уже есть. Смените роль в списке.")
        row = conn.execute(
            """
            insert into app_user (login, role)
            values (%s, %s)
            returning login, role, active, created_at, updated_at
            """,
            (login, role),
        ).fetchone()
        conn.commit()
    return _user_out(row)


def update_user(login: str, role: str, active: bool) -> dict:
    login = valid_login(login)
    role = valid_role(role)
    with connect() as conn:
        current = conn.execute(
            "select role, active from app_user where login = %s",
            (login,),
        ).fetchone()
        if current is None:
            raise LookupError("Учётная запись не найдена.")
        if current["role"] == "superadmin" and current["active"] and (role != "superadmin" or not active):
            others = conn.execute(
                """
                select count(*) as count
                from app_user
                where role = 'superadmin' and active and login <> %s
                """,
                (login,),
            ).fetchone()
            if others["count"] == 0:
                raise ValueError("Должен остаться хотя бы один активный суперадмин.")
        row = conn.execute(
            """
            update app_user
            set role = %s, active = %s, updated_at = now()
            where login = %s
            returning login, role, active, created_at, updated_at
            """,
            (role, active, login),
        ).fetchone()
        conn.commit()
    return _user_out(row)


def save_run(
    series: str,
    source: str,
    model: str,
    sum_score: dict,
    qty_score: dict,
    country_sum: dict | None = None,
    country_qty: dict | None = None,
) -> None:
    country_sum = country_sum or {}
    country_qty = country_qty or {}
    with connect() as conn:
        conn.execute(
            """
            insert into forecast_run (
                series, source, model,
                mape_sum, mape_qty, mae_sum, mae_qty, rmse_sum, rmse_qty, r2_sum, r2_qty,
                mape_country_sum, mape_country_qty
            )
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                series,
                source,
                model,
                sum_score.get("mape"),
                qty_score.get("mape"),
                sum_score.get("mae"),
                qty_score.get("mae"),
                sum_score.get("rmse"),
                qty_score.get("rmse"),
                sum_score.get("r2"),
                qty_score.get("r2"),
                country_sum.get("mape"),
                country_qty.get("mape"),
            ),
        )
        conn.commit()


def latest_runs() -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            """
            select
                series, source, model,
                mape_sum, mape_qty, mae_sum, mae_qty, rmse_sum, rmse_qty, r2_sum, r2_qty,
                mape_country_sum, mape_country_qty,
                trained_at
            from forecast_run
            order by trained_at desc, id desc
            """
        ).fetchall()
    return [_run_out(row) for row in rows]


def clear_runs() -> None:
    with connect() as conn:
        conn.execute("delete from forecast_run")
        conn.commit()


def _user_out(row: dict) -> dict:
    return {
        "login": row["login"],
        "role": row["role"],
        "active": row["active"],
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }


def _run_out(row: dict) -> dict:
    return {
        "series": row["series"],
        "source": row["source"],
        "model": row["model"],
        "mape_sum": row["mape_sum"],
        "mape_qty": row["mape_qty"],
        "mae_sum": row.get("mae_sum"),
        "mae_qty": row.get("mae_qty"),
        "rmse_sum": row.get("rmse_sum"),
        "rmse_qty": row.get("rmse_qty"),
        "r2_sum": row.get("r2_sum"),
        "r2_qty": row.get("r2_qty"),
        "mape_country_sum": row.get("mape_country_sum"),
        "mape_country_qty": row.get("mape_country_qty"),
        "trained_at": _iso(row["trained_at"]),
    }


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()
