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


def month_range(start: date, end: date, limit: int = 90) -> list[date]:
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


def mean_score(scores: list[dict]) -> dict:
    """Среднее метрик по странам. Пустой список оставляет все поля пустыми."""
    result = empty_score()
    for key in result:
        values = [score[key] for score in scores if score.get(key) is not None]
        if values:
            result[key] = sum(values) / len(values)
    return result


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
        # На сотнях тысяч строк 300 деревьев не успевают до таймаута шлюза.
        leaf = 20 if rows >= 80 else 1
        split = 50 if rows >= 80 else 2
        trees = 300 if rows < 20000 else 80
        return RandomForestRegressor(
            n_estimators=trees,
            max_depth=10,
            min_samples_leaf=leaf,
            min_samples_split=split,
            random_state=77,
            n_jobs=1,
        )
    if kind == "gbr":
        if rows >= 20000:
            return GradientBoostingRegressor(n_estimators=80, max_depth=3, random_state=77)
        return GradientBoostingRegressor(random_state=77)
    # На строках документов пакет 16 и 2000 шагов не укладываются в таймаут шлюза.
    # Сеть та же, (16, 8), но на длинной выборке она останавливается раньше.
    # Сумма в BYN — десятки тысяч, а признаки после StandardScaler около единицы.
    # Без масштаба цели сеть не дотягивается до этого уровня и рисует нули или уходит в сотни тысяч.
    from sklearn.compose import TransformedTargetRegressor
    from sklearn.preprocessing import StandardScaler

    if rows >= 4000:
        network = MLPRegressor(
            hidden_layer_sizes=(16, 8),
            activation="relu",
            solver="adam",
            batch_size=512,
            max_iter=160,
            early_stopping=True,
            n_iter_no_change=20,
            learning_rate="constant",
            learning_rate_init=0.001,
            random_state=77,
        )
    else:
        network = MLPRegressor(
            hidden_layer_sizes=(16, 8),
            activation="relu",
            solver="adam",
            batch_size=min(16, max(2, rows)),
            max_iter=2000,
            learning_rate="constant",
            learning_rate_init=0.001,
            random_state=77,
        )
    return TransformedTargetRegressor(regressor=network, transformer=StandardScaler())


def _settle(raw: float, actual: list[float], ahead: int, previous: float | None) -> float:
    """Дальний месяц подтянуть к уровню последнего года и сгладить шаг.

    Линейная регрессия и нейросеть продолжают найденный наклон. За шесть лет
    небольшой спад количества превращается в падение линии. Ближний месяц
    остаётся прогнозом модели, дальний возвращается к среднему последнего года.
    """
    if actual and not np.isfinite(raw):
        raw = float(actual[-1])
    elif not np.isfinite(raw):
        raw = 0.0
    window = actual[-12:] if len(actual) >= 12 else actual
    if not window:
        settled = raw
    else:
        anchor = sum(window) / len(window)
        damp = 0.96 ** max(ahead, 1)
        settled = anchor + damp * (raw - anchor)
    if previous is None:
        return float(settled)
    return float(0.8 * settled + 0.2 * previous)


def _predict_span(values: list[float], extra: int, model: str, origin: date) -> tuple[list[float], list[float]]:
    """Прогноз каждого известного месяца и продолжение после последнего факта.

    Известный месяц считается по фактическим предыдущим месяцам. Раньше на этих
    месяцах все модели подставляли одно и то же значение годичной давности.
    """
    if model in REGRESSION_MODELS and len(values) >= 4:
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
                known = [float(fitted.predict([_feature_row(values[:index], origin)])[0]) for index in range(len(values))]
                history = list(values)
                raw_future: list[float] = []
                for _ in range(extra):
                    raw_future.append(float(fitted.predict([_feature_row(history, origin)])[0]))
                    history.append(raw_future[-1])
                future: list[float] = []
                previous = float(values[-1]) if values else None
                for index, raw in enumerate(raw_future):
                    nxt = _settle(raw, values, index + 1, previous)
                    future.append(nxt)
                    previous = nxt
                return known, future
        except Exception:
            pass
    known = []
    for index in range(len(values)):
        if index >= 12:
            known.append(float(values[index - 12]))
        elif index:
            known.append(sum(values[:index]) / index)
        else:
            known.append(float(values[0]) if values else 0.0)
    return known, project(values, extra, model, origin)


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


def _grouped_score(keys: list[str], actual: list[float], predicted: list[float]) -> dict:
    """MAPE, MAE, RMSE и R² по суммам групп, а не по каждой строке документа."""
    totals_actual: dict[str, float] = {}
    totals_predicted: dict[str, float] = {}
    for key, left, right in zip(keys, actual, predicted):
        totals_actual[key] = totals_actual.get(key, 0.0) + float(left)
        totals_predicted[key] = totals_predicted.get(key, 0.0) + float(right)
    order = list(totals_actual)
    return regression_score(
        [totals_actual[key] for key in order],
        [totals_predicted[key] for key in order],
    )


def train_documents(rows: list[dict], model: str, target: str) -> dict:
    """Обучение регрессии на строках документов выбранного периода.

    Learn — все месяцы периода, кроме трёх последних. Test — эти три месяца.
    MAPE и остальные метрики считаются по месячным итогам Test и по итогу каждой страны,
    а не по отдельной строке: строка на одну упаковку иначе даёт тысячи процентов.
    """
    if model not in REGRESSION_MODELS:
        raise ValueError("Эта модель учится на месячных итогах, а не на строках документов.")
    prepared = []
    for row in rows:
        value = row.get(target)
        if value is None:
            continue
        prepared.append(
            {
                "doc_date": str(row["doc_date"])[:10],
                "year": int(row["year"] or 0),
                "month": int(row["month"] or 0),
                "code_gp": float(row["code_gp"] or 0),
                "currency": str(row.get("currency") or "BYN"),
                "country": str(row.get("country") or ""),
                "target": float(value),
            }
        )
    blank = {
        **empty_score(),
        "learn_rows": len(prepared),
        "test_rows": 0,
        "learn_start": None,
        "learn_end": None,
        "test_start": None,
        "test_end": None,
        "country": empty_score(),
        "country_count": 0,
    }
    if len(prepared) < 8:
        return blank
    months = sorted({item["doc_date"][:7] for item in prepared})
    test_months = set(months[-3:]) if len(months) >= 4 else set()
    if not test_months:
        cut = max(1, int(len(prepared) * 0.8))
        learn, test = prepared[:cut], prepared[cut:]
    else:
        learn = [item for item in prepared if item["doc_date"][:7] not in test_months]
        test = [item for item in prepared if item["doc_date"][:7] in test_months]
    if len(learn) < 4 or not test:
        blank["learn_rows"] = len(learn)
        blank["test_rows"] = len(test)
        return blank
    import pandas as pd
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    features = ["year", "month", "code_gp", "currency", "country"]
    encoder = ColumnTransformer(
        [
            ("num", StandardScaler(), ["year", "month", "code_gp"]),
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["currency", "country"]),
        ]
    )
    fitted = Pipeline([("prep", encoder), ("model", _estimator(model, len(learn)))])
    frame_learn = pd.DataFrame(learn)
    frame_test = pd.DataFrame(test)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fitted.fit(frame_learn[features], frame_learn["target"].to_numpy())
        predicted = [float(value) for value in fitted.predict(frame_test[features])]
    # MAPE по каждой строке раздувают упаковки с количеством 1. В таблице — итог месяца.
    score = _grouped_score([item["doc_date"][:7] for item in test], frame_test["target"].tolist(), predicted)
    country_actual: dict[str, float] = {}
    country_predicted: dict[str, float] = {}
    for item, guess in zip(test, predicted):
        country = item["country"].strip() or "Не указана"
        country_actual[country] = country_actual.get(country, 0.0) + item["target"]
        country_predicted[country] = country_predicted.get(country, 0.0) + guess
    countries = list(country_actual)
    country_score = regression_score(
        [country_actual[name] for name in countries],
        [country_predicted[name] for name in countries],
    )
    return {
        **score,
        "learn_rows": len(learn),
        "test_rows": len(test),
        "learn_start": min(item["doc_date"] for item in learn),
        "learn_end": max(item["doc_date"] for item in learn),
        "test_start": min(item["doc_date"] for item in test),
        "test_end": max(item["doc_date"] for item in test),
        "country": country_score,
        "country_count": len(countries),
    }


def score_loaded_countries(rows: list[dict], model: str, limit: int = 40) -> tuple[dict, dict]:
    """Хольт, бустинг и наивный прогноз: тот же расчёт отдельно по каждой стране выгрузки."""
    sums: dict[str, dict[date, float]] = {}
    quantities: dict[str, dict[date, float]] = {}
    weight: dict[str, float] = {}
    for row in rows:
        raw_date = row.get("doc_date")
        if not raw_date or row.get("line_byn") is None or row.get("qty") is None:
            continue
        month = date.fromisoformat(str(raw_date)[:10]).replace(day=1)
        country = str(row.get("country") or "").strip() or "Не указана"
        sums.setdefault(country, {})
        quantities.setdefault(country, {})
        sums[country][month] = sums[country].get(month, 0.0) + float(row["line_byn"])
        quantities[country][month] = quantities[country].get(month, 0.0) + float(row["qty"])
        weight[country] = weight.get(country, 0.0) + abs(float(row["qty"]))
    ranked = sorted(weight, key=weight.get, reverse=True)[:limit]
    sum_scores = []
    qty_scores = []
    for country in ranked:
        if len(sums[country]) < 6:
            continue
        last = max(sums[country])
        start = add_months(last, 1)
        end = add_months(start, 2)
        _, sum_score = forecast_window(sums[country], start, end, model)
        _, qty_score = forecast_window(quantities[country], start, end, model)
        sum_scores.append(sum_score)
        qty_scores.append(qty_score)
    return mean_score(sum_scores), mean_score(qty_scores)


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
    known, future = _predict_span(filled, steps, model, first)
    by_date: dict[date, float] = {}
    cursor = first
    for value in known:
        by_date[cursor] = value
        cursor = add_months(cursor, 1)
    for value in future:
        by_date[cursor] = value
        cursor = add_months(cursor, 1)
    points = []
    for day in window:
        points.append({"month": day.isoformat(), "value": float(by_date.get(day, 0.0))})
    return points, score


def overlay_bundle(
    monthly_rows: list[dict],
    start: date,
    end: date,
    fact_start: date | None,
    fact_end: date | None,
) -> dict:
    """Факт и четыре прогноза на одной оси месяцев. Факт пустой вне своего периода, прогноз — вне окна прогноза."""
    sums = {date.fromisoformat(str(row["month"])[:10]): float(row["total_byn"] or 0) for row in monthly_rows}
    qty = {date.fromisoformat(str(row["month"])[:10]): float(row["qty"] or 0) for row in monthly_rows}
    ordered = sorted(sums)
    begin = fact_start.replace(day=1) if fact_start else None
    finish = fact_end.replace(day=1) if fact_end else None
    fact_keys = [key for key in ordered if (begin is None or key >= begin) and (finish is None or key <= finish)]
    forecast_keys = month_range(start, end)
    months = sorted(set(fact_keys) | set(forecast_keys))
    fact_set = set(fact_keys)
    forecast_set = set(forecast_keys)
    models = []
    for model in REGRESSION_MODELS:
        sum_points, sum_score = forecast_window(sums, start, end, model) if sums else ([], empty_score())
        qty_points, qty_score = forecast_window(qty, start, end, model) if qty else ([], empty_score())
        sum_map = {date.fromisoformat(point["month"]): point["value"] for point in sum_points}
        qty_map = {date.fromisoformat(point["month"]): point["value"] for point in qty_points}
        models.append(
            {
                "model": model,
                "sum": [sum_map.get(month) if month in forecast_set else None for month in months],
                "qty": [qty_map.get(month) if month in forecast_set else None for month in months],
                "forecast_sum": sum(point["value"] for point in sum_points),
                "forecast_qty": sum(point["value"] for point in qty_points),
                "mape_sum": sum_score["mape"],
                "mape_qty": qty_score["mape"],
            }
        )
    return {
        "months": [month.isoformat() for month in months],
        "fact_sum": [sums[month] if month in fact_set else None for month in months],
        "fact_qty": [qty[month] if month in fact_set else None for month in months],
        "fact_total_sum": sum(sums[key] for key in fact_keys),
        "fact_total_qty": sum(qty[key] for key in fact_keys),
        "models": models,
        "empty": not bool(monthly_rows),
        "history_months": len(ordered),
        "forecast_start": start.isoformat(),
        "forecast_end": end.isoformat(),
    }
