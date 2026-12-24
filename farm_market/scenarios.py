"""Deterministic what-if comparisons for freshness-weighted planning."""

from __future__ import annotations

import math
from typing import Any

from .optimizer import optimize_network


def compare_scenarios(payload: dict[str, Any], penalties: Any) -> dict[str, Any]:
    """Run up to eight penalty scenarios against the same immutable network snapshot.

    Objective totals are deliberately not ranked across scenarios because each
    run uses a different freshness penalty. Transport cost, flow, fulfilment,
    transit time, and allocations are reported separately for decision review.
    """
    if not isinstance(penalties, list):
        raise ValueError("freshness_penalties must be an array.")
    if not 2 <= len(penalties) <= 8:
        raise ValueError("Provide between 2 and 8 freshness penalty scenarios.")

    normalized: list[float] = []
    for value in penalties:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Every freshness penalty must be a number.")
        number = float(value)
        if not math.isfinite(number) or not 0 <= number <= 100:
            raise ValueError("Each freshness penalty must be finite and between 0 and 100.")
        number = round(number, 4)
        if number in normalized:
            raise ValueError("Freshness penalty values must be unique at four-decimal precision.")
        normalized.append(number)

    baseline = optimize_network(payload, normalized[0])
    baseline_routes = {
        item["lane_id"]: item["quantity_kg"] for item in baseline["allocations"]
    }
    scenarios: list[dict[str, Any]] = []
    for index, penalty in enumerate(normalized):
        result = baseline if index == 0 else optimize_network(payload, penalty)
        routes = {item["lane_id"]: item["quantity_kg"] for item in result["allocations"]}
        changed_routes = sorted(
            lane_id for lane_id in set(baseline_routes) | set(routes)
            if baseline_routes.get(lane_id, 0) != routes.get(lane_id, 0)
        )
        scenarios.append({
            "scenario_id": f"S{index + 1}",
            "freshness_penalty_inr_per_kg_hour": penalty,
            "status": result["status"],
            "shipped_kg": result["shipped_kg"],
            "fulfillment_pct": result["fulfillment_pct"],
            "unfilled_demand_kg": result["unfilled_demand_kg"],
            "transport_cost_inr": result["transport_cost_inr"],
            "freshness_cost_inr": result["freshness_cost_inr"],
            "modeled_total_cost_inr": result["total_cost_inr"],
            "average_transit_hours": result["average_transit_hours"],
            "allocation_count": len(result["allocations"]),
            "changed_lane_count_vs_baseline": len(changed_routes),
            "changed_lane_ids_vs_baseline": changed_routes,
            "allocations": result["allocations"],
        })

    return {
        "baseline_scenario_id": "S1",
        "scenarios": scenarios,
        "comparison_guidance": [
            "All scenarios use the same farm, market, and lane snapshot.",
            "The first scenario is the reference for route-change counts.",
            "A higher freshness penalty can change selected routes and freshness cost.",
            "Modeled total costs must not be compared across different penalty values as though the penalty were a real carrier charge.",
            "Transport cost, shipped volume, fulfilment, and transit time are reported separately for operational interpretation.",
        ],
    }
