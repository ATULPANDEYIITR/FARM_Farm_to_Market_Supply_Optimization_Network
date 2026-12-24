"""Time-phased demand forecasting using transparent statistical baselines."""

from __future__ import annotations

import math
from typing import Any


def forecast_demand(observations: Any, horizon_periods: int = 3, window: int = 6) -> dict[str, Any]:
    """Forecast sequential demand observations with a damped linear trend.

    The result is an operational baseline, not a fitted seasonal ML model.
    Period labels are carried forward as sequential labels rather than parsed
    as calendar dates. Prediction bands are residual-based planning ranges.
    """
    if not isinstance(observations, list) or len(observations) < 3:
        raise ValueError("Provide at least three historical demand observations.")
    if len(observations) > 240:
        raise ValueError("A maximum of 240 historical demand observations is supported.")
    if isinstance(horizon_periods, bool) or not isinstance(horizon_periods, int) or not 1 <= horizon_periods <= 12:
        raise ValueError("horizon_periods must be a whole number between 1 and 12.")
    if isinstance(window, bool) or not isinstance(window, int) or not 2 <= window <= 24:
        raise ValueError("window must be a whole number between 2 and 24.")
    normalized: list[tuple[str, float]] = []
    seen: set[str] = set()
    for item in observations:
        if not isinstance(item, dict):
            raise ValueError("Each observation must be an object with period and demand_kg.")
        period = item.get("period")
        demand = item.get("demand_kg")
        if not isinstance(period, str) or not period.strip() or len(period.strip()) > 40:
            raise ValueError("Every period must be a non-empty label of at most 40 characters.")
        period = period.strip()
        if period in seen:
            raise ValueError(f"Duplicate demand period: {period}.")
        if isinstance(demand, bool) or not isinstance(demand, (int, float)):
            raise ValueError("demand_kg must be numeric.")
        value = float(demand)
        if not math.isfinite(value) or value < 0 or value > 1_000_000_000:
            raise ValueError("demand_kg must be finite and between 0 and 1,000,000,000.")
        seen.add(period)
        normalized.append((period, value))
    if len(normalized) < 3:
        raise ValueError("Provide at least three historical demand observations.")

    values = [value for _, value in normalized][-window:]
    labels = [label for label, _ in normalized]
    count = len(values)
    weights = list(range(1, count + 1))
    baseline = sum(value * weight for value, weight in zip(values, weights)) / sum(weights)
    differences = [values[index] - values[index - 1] for index in range(1, count)]
    trend = sum(differences) / len(differences)
    dampening = 0.75
    residuals = [values[index] - (values[index - 1] + trend) for index in range(1, count)]
    if len(residuals) > 1:
        residual_mean = sum(residuals) / len(residuals)
        residual_variance = sum((value - residual_mean) ** 2 for value in residuals) / (len(residuals) - 1)
    else:
        residual_variance = 0.0
    residual_sigma = math.sqrt(residual_variance)
    forecasts: list[dict[str, Any]] = []
    for step in range(1, horizon_periods + 1):
        trend_component = trend * (1 - dampening**step) / (1 - dampening)
        point = max(0.0, values[-1] + trend_component)
        spread = 1.645 * residual_sigma * math.sqrt(step)
        forecasts.append({
            "step": step,
            "period_label": f"Forecast +{step} after {labels[-1]}",
            "forecast_demand_kg": round(point),
            "planning_low_kg": round(max(0.0, point - spread)),
            "planning_high_kg": round(point + spread),
        })
    return {
        "method": "weighted moving average with damped linear trend",
        "historical_periods": len(normalized),
        "window_periods": count,
        "last_observed_demand_kg": round(values[-1], 2),
        "weighted_baseline_kg": round(baseline, 2),
        "forecast_level_kg": round(values[-1], 2),
        "trend_kg_per_period": round(trend, 2),
        "residual_sigma_kg": round(residual_sigma, 2),
        "forecasts": forecasts,
        "caveats": [
            "This baseline does not estimate annual seasonality or holiday effects.",
            "Planning ranges are residual-based indicators, not calibrated statistical confidence intervals.",
            "Use consistent period spacing and the same unit for all observations.",
            "A forecast is not a buyer commitment or a live market signal.",
        ],
    }
