from datetime import date

import pytest

from catalog import SALES
from domain_auth import DomainError, authenticate, is_test_login, normalize_login
from forecast_engine import (
    _estimator,
    add_months,
    forecast_window,
    mape,
    mean_score,
    month_range,
    overlay_bundle,
    project,
    score_loaded_countries,
    train_documents,
)
from sql_guard import guard_select
from ntlm_hint import read_ntlm
from trino_io import _local_currency, _physical_column, source_clause


def test_select_gets_a_limit():
    assert guard_select("select 1").endswith("limit 500")


def test_write_is_rejected():
    with pytest.raises(ValueError):
        guard_select("drop table app_user")
    with pytest.raises(ValueError):
        guard_select("select 1; delete from app_user")


def test_existing_limit_is_kept():
    assert guard_select("select 1 limit 10") == "select 1 limit 10"


def test_mape_skips_zero():
    assert mape([0, 10], [5, 12]) == pytest.approx(20)


def test_seasonal_naive_repeats_last_year():
    values = [float(index) for index in range(12)]
    assert project(values, 2, "naive") == [0.0, 1.0]


def test_forecast_window_continues_after_last_fact():
    history = {date(2024, month, 1): float(month) for month in range(1, 13)}
    points, score = forecast_window(history, date(2025, 1, 1), date(2025, 3, 1), "naive")
    assert [point["month"] for point in points] == ["2025-01-01", "2025-02-01", "2025-03-01"]
    assert points[0]["value"] == 1
    assert score["mape"] is not None
    assert score["mae"] is not None


def test_overlay_splits_fact_from_four_model_forecasts():
    rows = [
        {"month": date(2024, month, 1).isoformat(), "total_byn": float(month * 10), "qty": float(month)}
        for month in range(1, 13)
    ]
    bundle = overlay_bundle(rows, date(2025, 1, 1), date(2025, 2, 1), date(2024, 1, 1), date(2024, 12, 1))
    assert [item["model"] for item in bundle["models"]] == ["linear", "forest", "gbr", "mlp"]
    assert len(bundle["months"]) == 14
    assert bundle["fact_sum"][0] == 10
    assert bundle["fact_sum"][-1] is None
    assert bundle["models"][0]["sum"][0] is None
    assert bundle["models"][0]["sum"][-1] is not None
    assert all(len(item["sum"]) == len(item["qty"]) == 14 for item in bundle["models"])


def test_large_network_stops_before_the_gateway_timeout():
    model = _estimator("mlp", 20000).regressor
    assert model.early_stopping is True
    assert 80 < model.max_iter <= 200
    assert model.batch_size >= 256
    forest = _estimator("forest", 20000)
    assert forest.n_estimators == 80


def test_linear_model_scores_the_holdout():
    history = {
        date(year, month, 1): float((year - 2023) * 12 + month)
        for year in (2023, 2024)
        for month in range(1, 13)
    }
    points, score = forecast_window(history, date(2025, 1, 1), date(2025, 2, 1), "linear")
    assert len(points) == 2
    assert score["rmse"] is not None
    assert score["r2"] is not None


def test_source_clause_uses_loader_codes():
    asufp = source_clause(SALES, "asufp", "t", {"source_system", "date"})
    onec = source_clause(SALES, "onec", "t", {"source_system", "date"})
    assert "ASYFP" in asufp
    assert "АСУФП" in asufp
    assert "'1C'" in onec
    assert "ASYFP" not in onec
    assert "date '" not in asufp
    assert "date '" not in onec
    assert source_clause(SALES, "asufp", "t", {"date"}) == "1 = 0"
    assert "ASYFP" in source_clause(SALES, "asufp", "t", {"Source_System"})


def test_belarus_ruble_from_asufp_has_rate_one():
    clause = _local_currency("r")
    assert "BYN" in clause
    assert "BYR" in clause


def test_missing_preview_column_is_skipped_not_rejected():
    assert _physical_column("client", {"date", "source_system"}) is None
    assert _physical_column("Client", {"client"}) == "client"
    assert _physical_column("country_of_execution", {"country_of_execition"}) == "country_of_execition"
    assert _physical_column("counteragent", {"client", "date"}) == "client"
    assert _physical_column("client", {"client", "date"}) == "client"


def test_document_training_keeps_last_three_months_for_test():
    rows = []
    for month in range(1, 9):
        for index in range(3):
            rows.append(
                {
                    "doc_date": date(2024, month, index + 1).isoformat(),
                    "year": 2024,
                    "month": month,
                    "code_gp": index + 1,
                    "currency": "BYN",
                    "country": "BY",
                    "line_byn": 100 + month * 10 + index,
                    "qty": 5 + index,
                }
            )
    score = train_documents(rows, "linear", "line_byn")
    assert score["learn_rows"] == 15
    assert score["test_rows"] == 9
    assert score["learn_start"] == "2024-01-01"
    assert score["test_start"] == "2024-06-01"
    assert score["mae"] is not None
    assert score["country_count"] == 1
    assert score["mape"] is not None
    assert score["country"]["mape"] is not None


def test_monthly_total_keeps_a_one_pack_line_from_inflating_mape():
    rows = []
    for month in range(1, 9):
        rows.append(
            {
                "doc_date": date(2024, month, 1).isoformat(),
                "year": 2024,
                "month": month,
                "code_gp": 1,
                "currency": "BYN",
                "country": "Беларусь",
                "line_byn": 1000.0,
                "qty": 10,
            }
        )
        rows.append(
            {
                "doc_date": date(2024, month, 2).isoformat(),
                "year": 2024,
                "month": month,
                "code_gp": 2,
                "currency": "BYN",
                "country": "Беларусь",
                "line_byn": 1.0,
                "qty": 1,
            }
        )
    score = train_documents(rows, "linear", "line_byn")
    assert score["mape"] is not None
    assert score["mape"] < 500


def test_forecast_models_differ_on_months_that_already_happened():
    history = {date(2024, month, 1): float(month * 10) for month in range(1, 13)}
    linear, _ = forecast_window(history, date(2024, 6, 1), date(2024, 8, 1), "linear")
    naive, _ = forecast_window(history, date(2024, 6, 1), date(2024, 8, 1), "naive")
    assert [point["value"] for point in linear] != [point["value"] for point in naive]


def test_network_forecast_stays_on_the_sale_scale():
    history = {}
    cursor = date(2022, 1, 1)
    for index in range(36):
        history[cursor] = float(20000 + index * 400 + (8000 if cursor.month in (11, 12) else 0))
        cursor = add_months(cursor, 1)
    points, score = forecast_window(history, date(2024, 10, 1), date(2025, 3, 1), "mlp")
    peak = max(history.values())
    assert score["mape"] is not None and score["mape"] < 40
    assert all(0 <= point["value"] <= peak * 3 for point in points)


def test_six_year_forecast_returns_toward_the_recent_level():
    history = {}
    cursor = date(2023, 1, 1)
    for index in range(36):
        history[cursor] = float(22000 - index * 80)
        cursor = add_months(cursor, 1)
    points, _score = forecast_window(history, date(2026, 1, 1), add_months(date(2026, 1, 1), 71), "linear")
    recent = sum(list(history.values())[-12:]) / 12
    assert len(points) == 72
    assert points[-1]["value"] > recent * 0.75
    assert abs(points[0]["value"] - recent) / recent < 0.25


def test_forecast_span_allows_ninety_months():
    start = date(2024, 1, 1)
    assert len(month_range(start, add_months(start, 89))) == 90
    with pytest.raises(ValueError):
        month_range(start, add_months(start, 90))


def test_country_scores_average_each_country():
    assert mean_score([{"mape": 10, "mae": 1, "rmse": 2, "r2": 0.5}, {"mape": 30, "mae": None, "rmse": 4, "r2": -0.5}])["mape"] == 20
    rows = []
    for month in range(1, 9):
        for country, amount in (("Беларусь", 10), ("Россия", 4)):
            rows.append(
                {
                    "doc_date": date(2024, month, 1).isoformat(),
                    "country": country,
                    "qty": amount,
                    "line_byn": amount * 2,
                }
            )
    sum_score, qty_score = score_loaded_countries(rows, "naive")
    assert sum_score["mape"] is not None
    assert qty_score["mape"] is not None


def test_domain_password_is_required_before_any_lookup():
    with pytest.raises(DomainError):
        authenticate("user@company.local", "")
    with pytest.raises(DomainError):
        authenticate("COMPANY\\user", "")


def test_windows_login_comes_from_ntlm_name():
    import base64
    import struct

    def utf16(text: str) -> bytes:
        return text.encode("utf-16-le")

    dns = utf16("company.local")
    av = struct.pack("<HH", 4, len(dns)) + dns + struct.pack("<HH", 0, 0)
    blob = bytes([1, 1, 0, 0]) + (b"\x00" * 4) + (b"\x00" * 8) + (b"\x11" * 8) + (b"\x00" * 4) + av
    nt = (b"\x22" * 16) + blob
    user = utf16("Ivan")
    domain = utf16("COMPANY")
    payload = b""
    buffers = []
    for blob_part in (b"", nt, domain, user, b"", b""):
        buffers.append(struct.pack("<HHI", len(blob_part), len(blob_part), 64 + len(payload)))
        payload += blob_part
    raw = b"NTLMSSP\x00" + struct.pack("<I", 3) + b"".join(buffers) + struct.pack("<I", 1) + payload
    kind, login = read_ntlm(base64.b64encode(raw).decode())
    assert kind == 3
    assert login == "ivan@company.local"
    assert read_ntlm(base64.b64encode(b"NTLMSSP\x00" + struct.pack("<I", 1)).decode())[0] == 1


def test_domain_login_keeps_test_accounts():
    assert normalize_login("COMPANY\\Owner") == "owner@company"
    assert is_test_login("owner@company.local")
    assert not is_test_login("owner@company")


def test_long_period_is_rejected():
    history = {date(2024, 1, 1): 1.0}
    with pytest.raises(ValueError):
        forecast_window(history, date(2020, 1, 1), add_months(date(2020, 1, 1), 90), "naive")
