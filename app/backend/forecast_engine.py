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


def empty_score() -> dict:
    return {"mape": None, "mae": None, "rmse": None, "r2": None}


def regression_score(actual: list[float], predicted: list[float]) -> dict:
    """MAE, RMSE и R² как в Final.py, плюс MAPE на тех же точках."""
    if not actual or not predicted:
        return empty_score()
    pairs = list(zip(actual, predicted))
    count = len(pairs)
    mae = sum(abs(left - right) for left, right in pairs) / count
    rmse = (sum((left - right) ** 2 for left, right in pairs) / count) ** 0.5
    mean_actual = sum(left for left, _ in pairs) / count
    total = sum((left - mean_actual) ** 2 for left, _ in pairs)
    residual = sum((left - right) ** 2 for left, right in pairs)
    r2 = None if total == 0 else 1 - residual / total
    return {"mape": mape(actual, predicted), "mae": mae, "rmse": rmse, "r2": r2}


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


REGRESSION_MODELS = ("linear", "forest", "gbr", "mlp")


def _feature_row(history: list[float], origin: date) -> list[float]:
    """Признаки следующего месяца: номер, календарный месяц, лаги и среднее за 3 месяца."""
    step = len(history)
    calendar_month = add_months(origin, step).month
    previous = history[-1] if history else 0.0
    if len(history) >= 12:
        year_ago = history[-12]
    elif history:
        year_ago = sum(history) / len(history)
    else:
        year_ago = 0.0
    window = history[-3:] if history else [0.0]
    return [float(step), float(calendar_month), float(previous), float(year_ago), sum(window) / len(window)]


def _estimator(kind: str, rows: int):
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.neural_network import MLPRegressor

    if kind == "linear":
        return LinearRegression()
    if kind == "forest":
        # В Final.py лист от 20 строк и ветвление от 50: это рассчитано на тысячи заказов.
        # На коротком месячном ряду такие пороги оставляют одно число — среднее.
        leaf = 20 if rows >= 80 else 1
        split = 50 if rows >= 80 else 2
        return RandomForestRegressor(
            n_estimators=300,
            max_depth=10,
            min_samples_leaf=leaf,
            min_samples_split=split,
            random_state=77,
            n_jobs=1,
        )
    if kind == "gbr":
        return GradientBoostingRegressor(random_state=77)
    return MLPRegressor(
        hidden_layer_sizes=(16, 8),
        activation="relu",
        solver="adam",
        batch_size=min(16, max(2, rows)),
        max_iter=2000,
        learning_rate="constant",
        learning_rate_init=0.001,
        random_state=77,
    )


def _regression_project(values: list[float], horizon: int, model: str, origin: date) -> list[float] | None:
    if len(values) < 4:
        return None
    try:
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        features = [_feature_row(values[:index], origin) for index in range(len(values))]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fitted = Pipeline([
                ("scale", StandardScaler()),
                ("model", _estimator(model, len(values))),
            ])
            fitted.fit(features, values)
            history = list(values)
            output: list[float] = []
            for _ in range(horizon):
                predicted = float(fitted.predict([_feature_row(history, origin)])[0])
                output.append(predicted)
                history.append(predicted)
            return output
    except Exception:
        return None


def project(values: list[float], horizon: int, model: str, origin: date | None = None) -> list[float]:
    if horizon <= 0:
        return []
    if not values:
        return [0.0] * horizon
    if model in REGRESSION_MODELS:
        fitted = _regression_project(values, horizon, model, origin or date(2000, 1, 1))
        if fitted is not None:
            return fitted
    if model == "holt":
        holt = _holt(values, horizon)
        if holt is not None:
            return holt
    if model == "boost":
        boosted = _boost(values, horizon)
        if boosted is not None:
            return boosted
    return _seasonal_naive(values, horizon)


def holdout_score(values: list[float], model: str, origin: date) -> dict:
    if len(values) < 6:
        return empty_score()
    predicted = project(values[:-3], 3, model, origin)
    return regression_score(values[-3:], predicted)


def forecast_window(
    history: dict[date, float],
    start: date,
    end: date,
    model: str,
) -> tuple[list[dict], dict]:
    """history: первое число месяца -> значение. Возвращает точки окна и метрики на отложенных месяцах."""
    if not history:
        return [], empty_score()
    ordered = sorted(history)
    first, last = ordered[0], ordered[-1]
    filled: list[float] = []
    cursor = first
    while cursor <= last:
        filled.append(float(history.get(cursor, 0.0)))
        cursor = add_months(cursor, 1)
    score = holdout_score(filled, model, first)
    window = month_range(start, end)
    steps = 0
    probe = last
    while probe < window[-1]:
        probe = add_months(probe, 1)
        steps += 1
    future = project(filled, steps, model, first)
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
