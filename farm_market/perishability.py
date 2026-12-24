"""Perishability-aware allocation and deterministic fleet feasibility overlay."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from .domain import validate_network
from .optimizer import MinCostFlow


def _planning_time(value: Any) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if not isinstance(value, str):
        raise ValueError("planning_at must be an ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("planning_at must be a valid ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("planning_at must include a timezone.")
    return parsed.astimezone(timezone.utc)


def _vehicle_supports_storage(vehicle: dict[str, Any], required_storage: str) -> bool:
    capability_rank = {"ambient": 0, "chilled": 1, "frozen": 2}
    return capability_rank[vehicle["storage_capability"]] >= capability_rank[required_storage]


def optimize_perishable_network(
    payload: dict[str, Any],
    *,
    planning_at: Any = None,
    freshness_penalty_inr_per_kg_hour: float = 0.02,
) -> dict[str, Any]:
    """Allocate traceable inventory lots, excluding expired/incompatible routes.

    Fleet assignment is a transparent earliest-expiry-first heuristic after
    lot-to-market flow optimization. It reports any vehicle-capacity shortfall;
    it does not claim to solve a multi-commodity vehicle-routing problem.
    """
    network = validate_network(payload)
    if isinstance(freshness_penalty_inr_per_kg_hour, bool) or not isinstance(freshness_penalty_inr_per_kg_hour, (int, float)):
        raise ValueError("Freshness penalty must be numeric.")
    penalty = float(freshness_penalty_inr_per_kg_hour)
    if not math.isfinite(penalty) or not 0 <= penalty <= 100:
        raise ValueError("Freshness penalty must be finite and between 0 and 100.")
    now = _planning_time(planning_at)

    farms = {item["id"]: item for item in network["farms"]}
    markets = {item["id"]: item for item in network["markets"]}
    lanes = network["lanes"]
    lots = network["lots"]
    vehicles = [item for item in network["vehicles"] if item["enabled"]]
    diagnostics: list[dict[str, Any]] = []
    lane_candidates: dict[str, list[dict[str, Any]]] = {lane["id"]: [] for lane in lanes}

    for lot in lots:
        harvested = datetime.fromisoformat(lot["harvested_at"])
        age_hours = max(0.0, (now - harvested.astimezone(timezone.utc)).total_seconds() / 3600)
        remaining = lot["shelf_life_hours"] - age_hours
        farm = farms[lot["farm_id"]]
        for lane in lanes:
            if lane["farm_id"] != lot["farm_id"]:
                continue
            market = markets[lane["market_id"]]
            reasons: list[str] = []
            if not lane["enabled"]:
                reasons.append("Lane is disabled.")
            if farm["commodity"] != market["commodity"] or lot["commodity"] != market["commodity"]:
                reasons.append("Commodity does not match.")
            if lot["quality_score"] < market["min_quality_score"]:
                reasons.append("Lot quality is below market minimum.")
            if age_hours >= lot["shelf_life_hours"]:
                reasons.append("Inventory lot has expired.")
            if remaining < lane["transit_hours"]:
                reasons.append("Remaining shelf life is shorter than transit time.")
            if farm["quality_score"] < market["min_quality_score"]:
                reasons.append("Farm quality is below market minimum.")
            if lane["transit_hours"] > market["max_transit_hours"]:
                reasons.append("Lane transit time exceeds the market maximum.")
            matching_vehicles = [
                vehicle for vehicle in vehicles
                if vehicle["max_transit_hours"] >= lane["transit_hours"]
                and vehicle["max_distance_km"] >= lane["distance_km"]
                and _vehicle_supports_storage(vehicle, lot["required_storage"])
                and vehicle["available_trips"] > 0
            ]
            if not matching_vehicles:
                reasons.append("No enabled vehicle meets storage, distance, transit, and trip requirements.")
            quality_at_arrival = lot["quality_score"] - (
                lot["quality_decay_points_per_day"] * (age_hours + lane["transit_hours"]) / 24
            )
            if quality_at_arrival < market["min_quality_score"]:
                reasons.append("Estimated arrival quality falls below the market minimum.")
            candidate = {
                "lot_id": lot["id"], "lane_id": lane["id"], "farm_id": farm["id"],
                "market_id": market["id"], "market_name": market["name"],
                "eligible": not reasons, "reasons": reasons,
                "age_hours": round(age_hours, 2),
                "remaining_shelf_life_hours": round(max(0.0, remaining), 2),
                "remaining_shelf_life_at_arrival_hours": round(max(0.0, remaining - lane["transit_hours"]), 2),
                "quality_at_arrival": round(quality_at_arrival, 2),
                "candidate_vehicle_count": len(matching_vehicles),
            }
            diagnostics.append(candidate)
            if candidate["eligible"]:
                lane_candidates[lane["id"]].append({"lot": lot, "lane": lane, "market": market, "candidate": candidate})

    source = 0
    lot_offset = 1
    lane_offset = lot_offset + len(lots)
    market_offset = lane_offset + len(lanes)
    sink = market_offset + len(markets)
    solver = MinCostFlow(sink + 1)
    lot_nodes = {item["id"]: lot_offset + index for index, item in enumerate(lots)}
    lane_nodes = {item["id"]: lane_offset + index for index, item in enumerate(lanes)}
    market_nodes = {item["id"]: market_offset + index for index, item in enumerate(markets.values())}
    for lot in lots:
        solver.add_edge(source, lot_nodes[lot["id"]], lot["quantity_kg"], 0)
    for lane in lanes:
        solver.add_edge(lane_nodes[lane["id"]], market_nodes[lane["market_id"]], lane["capacity_kg"], 0)
    for market in markets.values():
        solver.add_edge(market_nodes[market["id"]], sink, market["demand_kg"], 0)

    lot_lane_edges: list[tuple[dict[str, Any], dict[str, Any], Any]] = []
    for candidates in lane_candidates.values():
        for entry in candidates:
            lot = entry["lot"]
            lane = entry["lane"]
            candidate = entry["candidate"]
            market = entry["market"]
            transport_cents = round(lane["cost_inr_per_kg"] * 100)
            freshness_cents = round(lane["transit_hours"] * penalty * 100)
            expiry_risk_cents = round(
                max(0.0, 24 - candidate["remaining_shelf_life_at_arrival_hours"]) * 0.05 * 100
            )
            cost = transport_cents + freshness_cents + expiry_risk_cents
            edge = solver.add_edge(lot_nodes[lot["id"]], lane_nodes[lane["id"]], lot["quantity_kg"], cost)
            lot_lane_edges.append((entry, {"cost_cents": cost, "market": market}, edge))

    shipped_kg, _ = solver.solve(source, sink)
    allocations: list[dict[str, Any]] = []
    assigned_lots: dict[str, int] = {}
    market_allocations: dict[str, int] = {market_id: 0 for market_id in markets}
    for entry, cost_data, edge in lot_lane_edges:
        quantity = edge.initial_capacity - edge.capacity
        if quantity <= 0:
            continue
        lot = entry["lot"]
        lane = entry["lane"]
        market = entry["market"]
        candidate = entry["candidate"]
        assigned_lots[lot["id"]] = assigned_lots.get(lot["id"], 0) + quantity
        market_allocations[market["id"]] += quantity
        allocations.append({
            "lot_id": lot["id"], "farm_id": lot["farm_id"], "farm_name": farms[lot["farm_id"]]["name"],
            "market_id": market["id"], "market_name": market["name"], "commodity": lot["commodity"],
            "lane_id": lane["id"], "quantity_kg": quantity,
            "transport_cost_inr": round(quantity * lane["cost_inr_per_kg"], 2),
            "transit_hours": lane["transit_hours"], "distance_km": lane["distance_km"],
            "remaining_shelf_life_at_arrival_hours": next(
                item["remaining_shelf_life_at_arrival_hours"] for item in diagnostics
                if item["lot_id"] == lot["id"] and item["lane_id"] == lane["id"]
            ),
            "quality_at_arrival": next(
                item["quality_at_arrival"] for item in diagnostics
                if item["lot_id"] == lot["id"] and item["lane_id"] == lane["id"]
            ),
            "procurement_cost_inr": round(quantity * lot["procurement_cost_inr_per_kg"], 2),
            "freshness_penalty_model_inr": round(quantity * lane["transit_hours"] * penalty, 2),
            "expiry_pressure_model_score_inr": round(
                quantity * max(0.0, 24 - candidate["remaining_shelf_life_at_arrival_hours"]) * 0.05, 2
            ),
        })

    remaining_trips = {vehicle["id"]: vehicle["available_trips"] for vehicle in vehicles}
    vehicle_assignments: list[dict[str, Any]] = []
    vehicle_assigned_by_lot: dict[str, int] = {}
    vehicle_assigned_by_market: dict[str, int] = {}
    fleet_operating_cost = 0.0
    unassigned_kg = 0
    lot_by_id = {lot["id"]: lot for lot in lots}
    lane_by_id = {lane["id"]: lane for lane in lanes}
    allocations.sort(key=lambda item: (item["remaining_shelf_life_at_arrival_hours"], item["market_name"]))
    for allocation in allocations:
        lot = lot_by_id[allocation["lot_id"]]
        lane = lane_by_id[allocation["lane_id"]]
        remaining_quantity = allocation["quantity_kg"]
        candidates = sorted(
            (
                vehicle for vehicle in vehicles
                if remaining_trips[vehicle["id"]] > 0
                and vehicle["max_transit_hours"] >= lane["transit_hours"]
                and vehicle["max_distance_km"] >= lane["distance_km"]
                and (lot["required_storage"] == "ambient" or vehicle["refrigerated"])
            ),
            key=lambda vehicle: (
                (vehicle["fixed_cost_per_trip_inr"] + vehicle["cost_per_km_inr"] * lane["distance_km"])
                / vehicle["capacity_kg"],
                vehicle["id"],
            ),
        )
        for vehicle in candidates:
            while remaining_quantity > 0 and remaining_trips[vehicle["id"]] > 0:
                carried = min(remaining_quantity, vehicle["capacity_kg"])
                operating_cost = vehicle["fixed_cost_per_trip_inr"] + vehicle["cost_per_km_inr"] * lane["distance_km"]
                remaining_trips[vehicle["id"]] -= 1
                remaining_quantity -= carried
                fleet_operating_cost += operating_cost
                vehicle_assigned_by_lot[allocation["lot_id"]] = vehicle_assigned_by_lot.get(allocation["lot_id"], 0) + carried
                vehicle_assigned_by_market[allocation["market_id"]] = vehicle_assigned_by_market.get(allocation["market_id"], 0) + carried
                vehicle_assignments.append({
                    "vehicle_id": vehicle["id"], "vehicle_name": vehicle["name"],
                    "lot_id": allocation["lot_id"], "lane_id": lane["id"],
                    "market_id": allocation["market_id"], "quantity_kg": carried,
                    "trip_cost_inr": round(operating_cost, 2),
                    "refrigerated": vehicle["refrigerated"],
                })
        allocation["vehicle_assigned_kg"] = allocation["quantity_kg"] - remaining_quantity
        allocation["vehicle_unassigned_kg"] = remaining_quantity
        allocation["fleet_operating_cost_inr"] = round(
            sum(item["trip_cost_inr"] for item in vehicle_assignments
                if item["lot_id"] == allocation["lot_id"] and item["lane_id"] == allocation["lane_id"]), 2
        )
        unassigned_kg += remaining_quantity

    total_demand = sum(market["demand_kg"] for market in markets.values())
    transport_cost = round(sum(item["transport_cost_inr"] for item in allocations), 2)
    procurement_cost = round(sum(item["procurement_cost_inr"] for item in allocations), 2)
    projected_revenue = 0.0
    revenue_available = True
    for item in allocations:
        sale_price = markets[item["market_id"]]["expected_sale_price_inr_per_kg"]
        if sale_price <= 0:
            revenue_available = False
        projected_revenue += item["quantity_kg"] * sale_price
    fleet_cost = round(fleet_operating_cost, 2)
    allocated = sum(item["quantity_kg"] for item in allocations)
    market_shortfalls = [
        {"market_id": market_id, "market_name": market["name"], "demand_kg": market["demand_kg"],
         "allocated_kg": market_allocations[market_id],
         "vehicle_assigned_kg": vehicle_assigned_by_market.get(market_id, 0),
         "fleet_unassigned_kg": market_allocations[market_id] - vehicle_assigned_by_market.get(market_id, 0),
         "unfilled_kg": market["demand_kg"] - market_allocations[market_id]}
        for market_id, market in markets.items() if market_allocations[market_id] < market["demand_kg"]
    ]
    fleet_shortfalls = [
        {
            "market_id": market_id,
            "market_name": market["name"],
            "planned_kg": market_allocations[market_id],
            "vehicle_assigned_kg": vehicle_assigned_by_market.get(market_id, 0),
            "fleet_unassigned_kg": market_allocations[market_id] - vehicle_assigned_by_market.get(market_id, 0),
        }
        for market_id, market in markets.items()
        if market_allocations[market_id] > vehicle_assigned_by_market.get(market_id, 0)
    ]
    lot_remaining = [
        {"lot_id": lot["id"], "farm_id": lot["farm_id"], "commodity": lot["commodity"],
         "available_kg": lot["quantity_kg"],
         "planned_allocated_kg": assigned_lots.get(lot["id"], 0),
         "allocated_kg": vehicle_assigned_by_lot.get(lot["id"], 0),
         "remaining_kg": lot["quantity_kg"] - vehicle_assigned_by_lot.get(lot["id"], 0)}
        for lot in lots if lot["quantity_kg"] > vehicle_assigned_by_lot.get(lot["id"], 0)
    ]
    modeled_operating_cost = round(transport_cost + procurement_cost + fleet_cost, 2)
    return {
        "status": "fleet_shortfall" if unassigned_kg else ("complete" if allocated == total_demand else "partial"),
        "planning_at": now.isoformat(timespec="seconds"),
        "total_supply_kg": sum(farm["available_kg"] for farm in farms.values()),
        "lot_supply_kg": sum(lot["quantity_kg"] for lot in lots),
        "total_demand_kg": total_demand,
        "allocated_kg": allocated,
        "vehicle_assigned_kg": allocated - unassigned_kg,
        "vehicle_unassigned_kg": unassigned_kg,
        "fulfillment_pct": round(allocated / total_demand * 100, 1) if total_demand else 100.0,
        "transport_cost_inr": transport_cost,
        "procurement_cost_inr": procurement_cost,
        "fleet_operating_cost_inr": fleet_cost,
        "modeled_operating_cost_inr": modeled_operating_cost,
        "freshness_penalty_model_inr": round(sum(item["freshness_penalty_model_inr"] for item in allocations), 2),
        "expiry_pressure_model_score_inr": round(sum(item["expiry_pressure_model_score_inr"] for item in allocations), 2),
        "projected_revenue_inr": round(projected_revenue, 2) if revenue_available and allocations and not unassigned_kg else None,
        "projected_margin_inr": round(projected_revenue - modeled_operating_cost, 2) if revenue_available and allocations and not unassigned_kg else None,
        "financial_projection_available": bool(revenue_available and allocations and not unassigned_kg),
        "allocations": allocations,
        "vehicle_assignments": vehicle_assignments,
        "market_shortfalls": market_shortfalls,
        "fleet_shortfalls": fleet_shortfalls,
        "lot_remaining": lot_remaining,
        "lot_route_diagnostics": diagnostics,
        "remaining_vehicle_trips": remaining_trips,
        "assumptions": [
            "Harvest dates, shelf life, quality decay, procurement costs, vehicle capacities, and operating costs are operator-supplied assumptions.",
            "Lots are allocated only when the estimated remaining shelf life covers transit and arrival quality meets market minimum.",
            "Fleet assignment is an earliest-expiry-first, lowest-estimated-trip-cost heuristic; it is not a globally optimal vehicle-routing solution.",
            "Freshness penalty and expiry pressure are optimizer decision scores, not cash expenses or carrier charges.",
            "Vehicle assignment shortfalls are reported separately; shipment allocations are not dispatch confirmations.",
            "Financial margin is shown only when every allocated market has an expected sale price greater than zero.",
            "No live traffic, weather, spot prices, vehicle telematics, or carrier availability is connected.",
        ],
    }
