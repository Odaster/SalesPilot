from datetime import date

import pytest

from forecast_engine import forecast_window, mape, project
from sql_guard import guard_select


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


def test_long_period_is_rejected():
    history = {date(2024, 1, 1): 1.0}
    with pytest.raises(ValueError):
        forecast_window(history, date(2020, 1, 1), date(2024, 1, 1), "naive")
