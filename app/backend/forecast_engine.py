"""Прогноз суммы и количества по месячному ряду.

Модель учится на факте. На запрошенные будущие месяцы отдаёт продолжение ряда.
Если в ряду меньше двух лет, Хольт–Уинтерс заменяется сезонным наивным прогнозом.
"""

from __future__ import annotations

import warnings
from datetime import date

import numpy as np


def add_months(day: date, count: int) -> date:
    month_index = day.month - 1 + count
    return date(day.year + month_index // 12, month_index % 12 + 1, 1)


def month_range(start: date, end: date, limit: int = 36) -> list[date]:
    start = start.replace(day=1)
    end = end.replace(day=1)
    if end < start:
        raise ValueError("Конец периода раньше начала.")
    items: list[date] = []
    cursor = start
    while cursor <= end:
        items.append(cursor)
        if len(items) > limit:
            raise ValueError(f"Период длиннее {limit} месяцев.")
        cursor = add_months(cursor, 1)
    return items


def mape(actual: list[float], predicted: list[float]) -> float | None:
    errors: list[float] = []
    for left, right in zip(actual, predicted):
        if left == 0:
            continue
        errors.append(abs(left - right) / abs(left))
    if not errors:
        return None
    return sum(errors) / len(errors) * 100


def _seasonal_naive(values: list[float], horizon: int) -> list[float]:
    history = list(values)
    output: list[float] = []
    for _ in range(horizon):
        nxt = history[-12] if len(history) >= 12 else (sum(history) / len(history) if history else 0.0)
        output.append(float(nxt))
        history.append(float(nxt))
    return output


def _holt(values: list[float], horizon: int) -> list[float] | None:
    if len(values) < 24:
        return None
    try:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                np.asarray(values, dtype=float),
                trend="add",
                seasonal="add",
                seasonal_periods=12,
                initialization_method="estimated",
            )
            fit = model.fit(optimized=True, use_brute=True)
            return [float(item) for item in fit.forecast(horizon)]
    except Exception:
        return None


def _boost(values: list[float], horizon: int) -> list[float] | None:
    if len(values) < 8:
        return None
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor

        x_rows = [[index, index % 12] for index in range(len(values))]
        model = HistGradientBoostingRegressor(max_depth=3, random_state=7)
        model.fit(x_rows, values)
        future = [[len(values) + step, (len(values) + step) % 12] for step in range(horizon)]
        return [float(item) for item in model.predict(future)]
    except Exception:
        return None


def project(values: list[float], horizon: int, model: str) -> list[float]:
    if horizon <= 0:
        return []
    if not values:
        return [0.0] * horizon
    if model == "holt":
        holt = _holt(values, horizon)
        if holt is not None:
            return holt
    if model == "boost":
        boosted = _boost(values, horizon)
        if boosted is not None:
            return boosted
    return _seasonal_naive(values, horizon)


def holdout_mape(values: list[float], model: str) -> float | None:
    if len(values) < 6:
        return None
    predicted = project(values[:-3], 3, model)
    return mape(values[-3:], predicted)


def forecast_window(
    history: dict[date, float],
    start: date,
    end: date,
    model: str,
) -> tuple[list[dict], float | None]:
    """history: первое число месяца -> значение. Возвращает точки окна и MAPE."""
    if not history:
        return [], None
    ordered = sorted(history)
    first, last = ordered[0], ordered[-1]
    filled: list[float] = []
    cursor = first
    while cursor <= last:
        filled.append(float(history.get(cursor, 0.0)))
        cursor = add_months(cursor, 1)
    score = holdout_mape(filled, model)
    window = month_range(start, end)
    steps = 0
    probe = last
    while probe < window[-1]:
        probe = add_months(probe, 1)
        steps += 1
    future = project(filled, steps, model)
    future_map: dict[date, float] = {}
    cursor = add_months(last, 1)
    for value in future:
        future_map[cursor] = value
        cursor = add_months(cursor, 1)
    points = []
    for day in window:
        if day in future_map:
            value = future_map[day]
        else:
            year_ago = add_months(day, -12)
            value = float(history.get(year_ago, history.get(day, 0.0)))
        points.append({"month": day.isoformat(), "value": value})
    return points, score
