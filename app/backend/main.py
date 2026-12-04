"""SalesPilot: локальный интерфейс прогноза поверх Trino и PostgreSQL."""

from __future__ import annotations

import os
from datetime import date

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel, Field

import db
from catalog import (
    ROLE_LABEL,
    SERIES,
    can_manage_users,
    can_sql,
    can_train,
    tables_for,
)
from domain_auth import DomainError, authenticate, is_test_login, normalize_login
from ntlm_hint import challenge_token, read_ntlm
from forecast_engine import REGRESSION_MODELS, empty_score, forecast_window, score_loaded_countries, train_documents
from sql_guard import guard_select
from trino_io import (
    TrinoUnavailable,
    bounds,
    country_quantity,
    document_rows,
    monthly,
    preview_with_source,
    run_select,
    search_nomenclature,
)

app = FastAPI(title="SalesPilot", docs_url=None, redoc_url=None)
SECRET = os.environ.get("SESSION_SECRET", "local-salespilot-session")
serializer = URLSafeTimedSerializer(SECRET, salt="salespilot")
COOKIE = "sp_session"
MAX_AGE = 60 * 60 * 12


class LoginBody(BaseModel):
    login: str
    password: str = ""


class UserBody(BaseModel):
    login: str
    role: str


class UserPatch(BaseModel):
    role: str
    active: bool = True


class SqlBody(BaseModel):
    query: str = Field(min_length=1, max_length=8000)


class TrainBody(BaseModel):
    table: str
    source: str
    model: str
    nomenclature: str | None = None
    start: date | None = None
    end: date | None = None


@app.on_event("startup")
def startup() -> None:
    try:
        db.init_db()
    except Exception as exc:
        app.state.db_error = str(exc)
    else:
        app.state.db_error = None


@app.exception_handler(TrinoUnavailable)
def trino_down(_request, exc: TrinoUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/api/health")
def health():
    return {"ok": app.state.db_error is None, "database": app.state.db_error}


@app.get("/api/windows-login")
def windows_login(request: Request):
    """Подсказка имени из сеанса Windows. Пароль здесь не проверяется и сессия не открывается."""
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.upper() == "NTLM" and token.strip():
        kind, login_name = read_ntlm(token)
        if kind == 1:
            return Response(status_code=401, headers={"WWW-Authenticate": f"NTLM {challenge_token()}"})
        if kind == 3:
            return {"login": login_name}
        return {"login": None}
    return Response(status_code=401, headers={"WWW-Authenticate": "NTLM"})


@app.post("/api/login")
def login(body: LoginBody, response: Response):
    _db()
    entered = normalize_login(body.login)
    shown = entered
    if is_test_login(entered):
        login_name = entered
    else:
        try:
            identity = authenticate(body.login, body.password)
        except DomainError as exc:
            raise HTTPException(401, str(exc)) from exc
        login_name = identity.login
        shown = identity.display_name or identity.login
    try:
        login_name = db.valid_login(login_name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    user = db.find_user(login_name)
    if user is None or not user["active"]:
        raise HTTPException(401, "Активной доменной учётной записи с такой ролью нет.")
    token = serializer.dumps({"login": user["login"], "name": shown})
    response.set_cookie(COOKIE, token, max_age=MAX_AGE, httponly=True, samesite="lax", path="/")
    opened = dict(user)
    opened["name"] = shown
    return _public_user(opened)


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/me")
def me(sp_session: str | None = Cookie(default=None)):
    return _public_user(_current(sp_session))


@app.get("/api/meta")
def meta(sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    tables = []
    for key in tables_for(user["role"]):
        series = SERIES[key]
        tables.append(
            {
                "key": series.key,
                "label": series.label,
                "forecast": series.forecast,
                "columns": [{"key": column.key, "label": column.label} for column in series.columns],
            }
        )
    return {
        "user": _public_user(user),
        "tables": tables,
        "sources": [
            {"key": "asufp", "label": "АСУФП", "code": "ASYFP"},
            {"key": "onec", "label": "1С", "code": "1C"},
        ],
        "roles": [{"key": key, "label": label} for key, label in ROLE_LABEL.items()],
        "local_login": True,
    }


@app.get("/api/bounds")
def read_bounds(table: str, source: str, sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    series = _series(table, user["role"])
    _source(source)
    try:
        return bounds(series, source)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/nomenclature")
def nomenclature(table: str, source: str, q: str = "", sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    series = _series(table, user["role"])
    if not series.forecast:
        raise HTTPException(400, "У курсов валют нет номенклатуры.")
    _source(source)
    try:
        return {"items": search_nomenclature(series, source, q)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/preview")
def read_preview(
    table: str,
    source: str,
    start: date,
    end: date,
    columns: str = "",
    sp_session: str | None = Cookie(default=None),
):
    user = _current(sp_session)
    series = _series(table, user["role"])
    _source(source)
    keys = [item for item in columns.split(",") if item] if columns else []
    if user["role"] == "sales":
        keys = [column.key for column in series.columns]
    try:
        return preview_with_source(series, source, start, end, keys)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/overview")
def overview(
    fact_start: date | None = None,
    fact_end: date | None = None,
    sales_source: str = "asufp",
    requests_source: str = "asufp",
    production_source: str = "asufp",
    forecast_start: date | None = None,
    forecast_end: date | None = None,
    model: str = "holt",
    sp_session: str | None = Cookie(default=None),
):
    _current(sp_session)
    if fact_start and fact_end and fact_end < fact_start:
        raise HTTPException(400, "Конец периода раньше начала.")
    chosen = {
        "sales": _source(sales_source),
        "requests": _source(requests_source),
        "production": _source(production_source),
    }
    rows = []
    try:
        for key, source in chosen.items():
            history = _history(SERIES[key], source, None)
            start, end = _window(history, forecast_start, forecast_end)
            summary = _summarize(history, start, end, _model(model), fact_start=fact_start, fact_end=fact_end)
            summary["table"] = key
            summary["label"] = SERIES[key].label
            summary["source"] = source
            rows.append(summary)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"rows": rows}


@app.get("/api/forecast")
def forecast(
    table: str,
    source: str,
    start: date,
    end: date,
    nomenclature: str = "",
    fact_months: int = 6,
    model: str = "holt",
    sp_session: str | None = Cookie(default=None),
):
    user = _current(sp_session)
    series = _series(table, user["role"])
    if not series.forecast:
        raise HTTPException(400, "По курсам валют прогноз не строится.")
    source = _source(source)
    model = _model(model)
    if fact_months not in (6, 12):
        raise HTTPException(400, "Окно факта: 6 или 12 месяцев.")
    name = nomenclature.strip() or None
    history = _history(series, source, name)
    try:
        summary = _summarize(history, start, end, model, fact_months=fact_months)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    summary["table"] = series.key
    summary["label"] = series.label
    summary["source"] = source
    summary["nomenclature"] = name or "Вся номенклатура"
    summary["model"] = model
    return summary


@app.get("/api/countries")
def countries(
    table: str,
    source: str,
    start: date,
    end: date,
    sp_session: str | None = Cookie(default=None),
):
    user = _current(sp_session)
    series = _series(table, user["role"])
    if not series.forecast:
        raise HTTPException(400, "По курсам валют разрез по странам не строится.")
    _source(source)
    try:
        return {"rows": country_quantity(series, _source(source), start, end)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/sql")
def sql(body: SqlBody, sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    if not can_sql(user["role"]):
        raise HTTPException(403, "SQL доступен только суперадмину.")
    try:
        statement = guard_select(body.query)
        return run_select(statement)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/train")
def train(body: TrainBody, sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    if not can_train(user["role"]):
        raise HTTPException(403, "Обучение доступно только суперадмину.")
    series = _series(body.table, user["role"])
    if not series.forecast:
        raise HTTPException(400, "По курсам валют модель не учится.")
    source = _source(body.source)
    model = _model(body.model)
    name = (body.nomenclature or "").strip() or None
    if body.start and body.end and body.end < body.start:
        raise HTTPException(400, "Конец периода раньше начала.")
    history = _clip_history(_history(series, source, name), body.start, body.end)
    sums = {date.fromisoformat(str(row["month"])[:10]): float(row["total_byn"] or 0) for row in history}
    qty = {date.fromisoformat(str(row["month"])[:10]): float(row["qty"] or 0) for row in history}
    if not sums:
        raise HTTPException(400, "В выбранном периоде нет строк для обучения.")
    period_start = body.start or min(sums)
    period_end = body.end or max(sums)
    detail: dict = {
        "trained_on": "months",
        "history_months": len(sums),
        "document_rows": None,
        "truncated": False,
        "learn_rows": None,
        "test_rows": None,
        "learn_start": None,
        "learn_end": None,
        "test_start": None,
        "test_end": None,
    }
    if model in REGRESSION_MODELS:
        loaded = document_rows(series, source, period_start, period_end, name)
        sum_score = train_documents(loaded["rows"], model, "line_byn")
        qty_score = train_documents(loaded["rows"], model, "qty")
        detail.update(
            {
                "trained_on": "rows",
                "document_rows": len(loaded["rows"]),
                "truncated": loaded["truncated"],
                "learn_rows": sum_score["learn_rows"],
                "test_rows": sum_score["test_rows"],
                "learn_start": sum_score["learn_start"],
                "learn_end": sum_score["learn_end"],
                "test_start": sum_score["test_start"],
                "test_end": sum_score["test_end"],
            }
        )
        country_sum = sum_score.get("country") or empty_score()
        country_qty = qty_score.get("country") or empty_score()
        detail["country_count"] = sum_score.get("country_count") or 0
    else:
        last = max(sums)
        start = date(last.year + (1 if last.month == 12 else 0), 1 if last.month == 12 else last.month + 1, 1)
        end_month = start.month + 2
        end = date(start.year + (end_month - 1) // 12, (end_month - 1) % 12 + 1, 1)
        _, sum_score = forecast_window(sums, start, end, model)
        _, qty_score = forecast_window(qty, start, end, model)
        ordered = sorted(sums)
        test_keys = ordered[-3:]
        learn_keys = ordered[:-3]
        detail.update(
            {
                "learn_rows": len(learn_keys),
                "test_rows": len(test_keys),
                "learn_start": learn_keys[0].isoformat() if learn_keys else None,
                "learn_end": learn_keys[-1].isoformat() if learn_keys else None,
                "test_start": test_keys[0].isoformat() if test_keys else None,
                "test_end": test_keys[-1].isoformat() if test_keys else None,
            }
        )
        loaded = document_rows(series, source, period_start, period_end, name)
        country_sum, country_qty = score_loaded_countries(loaded["rows"], model)
        detail["document_rows"] = len(loaded["rows"])
        detail["truncated"] = loaded["truncated"]
        detail["country_count"] = len({(row.get("country") or "").strip() or "Не указана" for row in loaded["rows"]})
    db.save_run(series.key, source, model, sum_score, qty_score, country_sum, country_qty)
    return {
        "series": series.key,
        "source": source,
        "model": model,
        "mape_sum": sum_score["mape"],
        "mape_qty": qty_score["mape"],
        "mae_sum": sum_score["mae"],
        "mae_qty": qty_score["mae"],
        "rmse_sum": sum_score["rmse"],
        "rmse_qty": qty_score["rmse"],
        "r2_sum": sum_score["r2"],
        "r2_qty": qty_score["r2"],
        "mape_country_sum": country_sum.get("mape"),
        "mape_country_qty": country_qty.get("mape"),
        "runs": db.latest_runs(),
        **detail,
    }


@app.delete("/api/train")
def clear_train_log(sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    if not can_train(user["role"]):
        raise HTTPException(403, "Обучение доступно только суперадмину.")
    db.clear_runs()
    return {"runs": []}


@app.get("/api/train")
def train_log(sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    if not can_train(user["role"]):
        raise HTTPException(403, "Обучение доступно только суперадмину.")
    return {"runs": db.latest_runs()}


@app.get("/api/users")
def users(sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    if not can_manage_users(user["role"]):
        raise HTTPException(403, "Права меняет только суперадмин.")
    return {"users": db.list_users()}


@app.post("/api/users")
def create_user(body: UserBody, sp_session: str | None = Cookie(default=None)):
    user = _current(sp_session)
    if not can_manage_users(user["role"]):
        raise HTTPException(403, "Права меняет только суперадмин.")
    try:
        created = db.add_user(body.login, body.role)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return created


@app.patch("/api/users/{login}")
def patch_user(login: str, body: UserPatch, sp_session: str | None = Cookie(default=None)):
    actor = _current(sp_session)
    if not can_manage_users(actor["role"]):
        raise HTTPException(403, "Права меняет только суперадмин.")
    try:
        return db.update_user(login, body.role, body.active)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _db() -> None:
    if app.state.db_error:
        raise HTTPException(503, "База пользователей недоступна. Запустите контейнер salespilot-db.")


def _current(token: str | None) -> dict:
    _db()
    if not token:
        raise HTTPException(401, "Нужен вход.")
    try:
        payload = serializer.loads(token, max_age=MAX_AGE)
    except (BadSignature, SignatureExpired) as exc:
        raise HTTPException(401, "Сессия закончилась. Войдите снова.") from exc
    user = db.find_user(payload.get("login", ""))
    if user is None or not user["active"]:
        raise HTTPException(401, "Учётная запись отключена.")
    found = dict(user)
    found["name"] = payload.get("name") or found["login"]
    return found


def _public_user(user: dict) -> dict:
    return {
        "login": user["login"],
        "name": user.get("name") or user["login"],
        "role": user["role"],
        "role_label": ROLE_LABEL[user["role"]],
        "active": user["active"],
    }


def _series(table: str, role: str):
    if table not in tables_for(role):
        raise HTTPException(403, "Эта таблица для вашей роли закрыта.")
    return SERIES[table]


def _source(source: str) -> str:
    if source not in ("asufp", "onec"):
        raise HTTPException(400, "Источник: 1С или АСУФП.")
    return source


def _model(model: str) -> str:
    if model not in ("holt", "boost", "naive", "linear", "forest", "gbr", "mlp"):
        raise HTTPException(400, "Неизвестная модель.")
    return model


def _history(series, source: str, nomenclature: str | None) -> list[dict]:
    try:
        return monthly(series, source, nomenclature)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _clip_history(history: list[dict], start: date | None, end: date | None) -> list[dict]:
    if start is None and end is None:
        return history
    kept = []
    for row in history:
        day = date.fromisoformat(str(row["month"])[:10])
        if start and day < start.replace(day=1):
            continue
        if end and day > end:
            continue
        kept.append(row)
    return kept


def _window(history: list[dict], start: date | None, end: date | None) -> tuple[date, date]:
    if start and end:
        return start, end
    if history:
        last = date.fromisoformat(str(history[-1]["month"])[:10])
        begin = date(last.year + (1 if last.month == 12 else 0), 1 if last.month == 12 else last.month + 1, 1)
    else:
        begin = date(2026, 12, 1)
    finish_month = begin.month + 2
    finish = date(begin.year + (finish_month - 1) // 12, (finish_month - 1) % 12 + 1, 1)
    return begin, finish


def _summarize(
    history: list[dict],
    start: date,
    end: date,
    model: str,
    fact_months: int | None = None,
    fact_start: date | None = None,
    fact_end: date | None = None,
) -> dict:
    sums = {date.fromisoformat(str(row["month"])[:10]): float(row["total_byn"] or 0) for row in history}
    qty = {date.fromisoformat(str(row["month"])[:10]): float(row["qty"] or 0) for row in history}
    ordered = sorted(sums)
    if fact_start or fact_end:
        begin = fact_start.replace(day=1) if fact_start else None
        finish = fact_end.replace(day=1) if fact_end else None
        fact_keys = [key for key in ordered if (begin is None or key >= begin) and (finish is None or key <= finish)]
    else:
        fact_keys = ordered[-(fact_months or 12):]
    sum_points, sum_score = forecast_window(sums, start, end, model) if sums else ([], empty_score())
    qty_points, qty_score = forecast_window(qty, start, end, model) if qty else ([], empty_score())
    return {
        "fact_sum": sum(sums[key] for key in fact_keys),
        "fact_qty": sum(qty[key] for key in fact_keys),
        "forecast_sum": sum(point["value"] for point in sum_points),
        "forecast_qty": sum(point["value"] for point in qty_points),
        "sum_points": sum_points,
        "qty_points": qty_points,
        "fact_labels": [key.isoformat() for key in fact_keys],
        "mape_sum": sum_score["mape"],
        "mape_qty": qty_score["mape"],
        "mae_sum": sum_score["mae"],
        "mae_qty": qty_score["mae"],
        "rmse_sum": sum_score["rmse"],
        "rmse_qty": qty_score["rmse"],
        "r2_sum": sum_score["r2"],
        "r2_qty": qty_score["r2"],
        "forecast_start": start.isoformat(),
        "forecast_end": end.isoformat(),
        "history_months": len(ordered),
        "sum_series": [{"month": key.isoformat(), "value": sums[key]} for key in fact_keys] + sum_points,
        "qty_series": [{"month": key.isoformat(), "value": qty[key]} for key in fact_keys] + qty_points,
        "empty": not bool(history),
    }

