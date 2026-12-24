"""Explainable capacitated minimum-cost-flow shipment optimizer."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from typing import Any

from .domain import validate_network


@dataclass
class Edge:
    to: int
    reverse: int
    capacity: int
    cost: int
    initial_capacity: int


class MinCostFlow:
    """Successive shortest augmenting paths with reduced-cost potentials."""

    def __init__(self, size: int) -> None:
        if size < 2:
            raise ValueError("The flow graph must contain at least two nodes.")
        self.graph: list[list[Edge]] = [[] for _ in range(size)]

    def add_edge(self, source: int, target: int, capacity: int, cost: int) -> Edge:
        if not (0 <= source < len(self.graph) and 0 <= target < len(self.graph)):
            raise ValueError("Flow edge contains an invalid node.")
        if source == target or capacity < 0 or cost < 0:
            raise ValueError("Forward flow edges require distinct nodes and non-negative capacity and cost.")
        forward = Edge(target, len(self.graph[target]), capacity, cost, capacity)
        reverse = Edge(source, len(self.graph[source]), 0, -cost, 0)
        self.graph[source].append(forward)
        self.graph[target].append(reverse)
        return forward

    def solve(self, source: int, sink: int) -> tuple[int, int]:
        size = len(self.graph)
        if not (0 <= source < size and 0 <= sink < size) or source == sink:
            raise ValueError("Source and sink must be distinct valid nodes.")
        flow = 0
        total_cost = 0
        potential = [0] * size
        infinity = 10**30

        while True:
            distance = [infinity] * size
            previous_node = [-1] * size
            previous_edge = [-1] * size
            distance[source] = 0
            queue: list[tuple[int, int]] = [(0, source)]

            while queue:
                current_distance, node = heapq.heappop(queue)
                if current_distance != distance[node]:
                    continue
                for edge_index, edge in enumerate(self.graph[node]):
                    if edge.capacity <= 0:
                        continue
                    reduced_cost = edge.cost + potential[node] - potential[edge.to]
                    candidate = current_distance + reduced_cost
                    if candidate < distance[edge.to]:
                        distance[edge.to] = candidate
                        previous_node[edge.to] = node
                        previous_edge[edge.to] = edge_index
                        heapq.heappush(queue, (candidate, edge.to))

            if distance[sink] == infinity:
                break
            for node, value in enumerate(distance):
                if value != infinity:
                    potential[node] += value

            increment = infinity
            node = sink
            while node != source:
                parent = previous_node[node]
                if parent < 0:
                    increment = 0
                    break
                edge = self.graph[parent][previous_edge[node]]
                increment = min(increment, edge.capacity)
                node = parent
            if increment <= 0:
                break

            node = sink
            path_cost = 0
            while node != source:
                parent = previous_node[node]
                edge = self.graph[parent][previous_edge[node]]
                path_cost += edge.cost
                edge.capacity -= increment
                self.graph[node][edge.reverse].capacity += increment
                node = parent
            flow += increment
            total_cost += increment * path_cost

        return flow, total_cost


def _lane_diagnostic(lane: dict[str, Any], farm: dict[str, Any], market: dict[str, Any]) -> dict[str, Any]:
    reasons: list[str] = []
    if not lane["enabled"]:
        reasons.append("Lane is disabled.")
    if lane["capacity_kg"] <= 0:
        reasons.append("Lane capacity is zero.")
    if farm["commodity"] != market["commodity"]:
        reasons.append("Farm and market commodities do not match.")
    if farm["quality_score"] < market["min_quality_score"]:
        reasons.append("Farm quality is below the market minimum.")
    if lane["transit_hours"] > market["max_transit_hours"]:
        reasons.append("Transit time exceeds the market maximum.")
    if farm["available_kg"] <= 0:
        reasons.append("Farm has no available supply.")
    if market["demand_kg"] <= 0:
        reasons.append("Market has no outstanding demand.")
    eligible = not reasons
    upper_bound = min(lane["capacity_kg"], farm["available_kg"], market["demand_kg"]) if eligible else 0
    return {
        "lane_id": lane["id"],
        "farm_id": farm["id"],
        "farm_name": farm["name"],
        "market_id": market["id"],
        "market_name": market["name"],
        "eligible": eligible,
        "reasons": reasons,
        "capacity_upper_bound_kg": upper_bound,
        "transport_cost_inr_per_kg": lane["cost_inr_per_kg"],
        "transit_hours": lane["transit_hours"],
    }


def optimize_network(payload: dict[str, Any], freshness_penalty_inr_per_kg_hour: float = 0.02) -> dict[str, Any]:
    """Maximize feasible demand flow, then minimize modeled cost for that flow.

    The model is a capacitated bipartite farm-to-market network. Feasibility
    diagnostics are returned for every lane, including excluded lanes, so the
    operator can understand which constraints shaped the result.
    """
    network = validate_network(payload)
    if isinstance(freshness_penalty_inr_per_kg_hour, bool) or not isinstance(freshness_penalty_inr_per_kg_hour, (float, int)):
        raise ValueError("Freshness penalty must be a number.")
    penalty = float(freshness_penalty_inr_per_kg_hour)
    if not math.isfinite(penalty) or not 0 <= penalty <= 100:
        raise ValueError("Freshness penalty must be finite and between INR 0 and INR 100 per kg-hour.")

    farms = network["farms"]
    markets = network["markets"]
    farm_by_id = {farm["id"]: farm for farm in farms}
    market_by_id = {market["id"]: market for market in markets}
    source = 0
    farm_offset = 1
    market_offset = farm_offset + len(farms)
    sink = market_offset + len(markets)
    solver = MinCostFlow(sink + 1)
    farm_node = {farm["id"]: farm_offset + index for index, farm in enumerate(farms)}
    market_node = {market["id"]: market_offset + index for index, market in enumerate(markets)}

    for farm in farms:
        solver.add_edge(source, farm_node[farm["id"]], farm["available_kg"], 0)
    for market in markets:
        solver.add_edge(market_node[market["id"]], sink, market["demand_kg"], 0)

    lane_edges: list[tuple[dict[str, Any], Edge]] = []
    lane_diagnostics: list[dict[str, Any]] = []
    for lane in network["lanes"]:
        farm = farm_by_id[lane["farm_id"]]
        market = market_by_id[lane["market_id"]]
        diagnostic = _lane_diagnostic(lane, farm, market)
        lane_diagnostics.append(diagnostic)
        if not diagnostic["eligible"]:
            continue
        transport_cents = round(lane["cost_inr_per_kg"] * 100)
        freshness_cents = round(lane["transit_hours"] * penalty * 100)
        unit_cost_cents = transport_cents + freshness_cents
        edge = solver.add_edge(
            farm_node[farm["id"]],
            market_node[market["id"]],
            diagnostic["capacity_upper_bound_kg"],
            unit_cost_cents,
        )
        lane_edges.append((lane, edge))

    shipped_kg, _ = solver.solve(source, sink)
    allocations: list[dict[str, Any]] = []
    transport_cost_cents = 0
    freshness_cost_cents = 0
    transit_weighted_hours = 0
    shipped_by_farm = {farm["id"]: 0 for farm in farms}
    shipped_by_market = {market["id"]: 0 for market in markets}

    for lane, edge in lane_edges:
        quantity = edge.initial_capacity - edge.capacity
        if quantity <= 0:
            continue
        farm = farm_by_id[lane["farm_id"]]
        market = market_by_id[lane["market_id"]]
        transport_unit_cents = round(lane["cost_inr_per_kg"] * 100)
        freshness_unit_cents = round(lane["transit_hours"] * penalty * 100)
        transport_cost_cents += quantity * transport_unit_cents
        freshness_cost_cents += quantity * freshness_unit_cents
        transit_weighted_hours += quantity * lane["transit_hours"]
        shipped_by_farm[farm["id"]] += quantity
        shipped_by_market[market["id"]] += quantity
        allocations.append({
            "lane_id": lane["id"],
            "farm_id": farm["id"],
            "farm_name": farm["name"],
            "market_id": market["id"],
            "market_name": market["name"],
            "commodity": farm["commodity"],
            "quantity_kg": quantity,
            "cost_inr_per_kg": round(lane["cost_inr_per_kg"], 2),
            "transit_hours": lane["transit_hours"],
            "transport_cost_inr": round(quantity * transport_unit_cents / 100, 2),
            "freshness_cost_inr": round(quantity * freshness_unit_cents / 100, 2),
            "modeled_cost_inr": round(quantity * (transport_unit_cents + freshness_unit_cents) / 100, 2),
        })

    total_demand = sum(market["demand_kg"] for market in markets)
    total_supply = sum(farm["available_kg"] for farm in farms)
    transport_cost = round(transport_cost_cents / 100, 2)
    freshness_cost = round(freshness_cost_cents / 100, 2)

    market_analysis: list[dict[str, Any]] = []
    for market in markets:
        related = [item for item in lane_diagnostics if item["market_id"] == market["id"]]
        eligible_count = sum(1 for item in related if item["eligible"])
        inbound_upper_bound = sum(item["capacity_upper_bound_kg"] for item in related)
        allocated = shipped_by_market[market["id"]]
        unfilled = market["demand_kg"] - allocated
        if unfilled <= 0:
            explanation = "Registered demand is fully allocated."
        elif eligible_count == 0:
            explanation = "No inbound lane satisfies all commodity, quality, transit, capacity, and availability rules."
        else:
            explanation = "Eligible inbound capacity or shared farm supply is insufficient to cover the remaining demand."
        market_analysis.append({
            "market_id": market["id"],
            "market_name": market["name"],
            "commodity": market["commodity"],
            "demand_kg": market["demand_kg"],
            "allocated_kg": allocated,
            "unfilled_kg": unfilled,
            "eligible_inbound_lanes": eligible_count,
            "inbound_lane_capacity_upper_bound_kg": inbound_upper_bound,
            "explanation": explanation,
        })

    commodity_totals: dict[str, dict[str, Any]] = {}
    for item in allocations:
        key = item["commodity"]
        entry = commodity_totals.setdefault(key, {
            "commodity": key, "allocated_kg": 0,
            "transport_cost_inr": 0.0, "freshness_cost_inr": 0.0,
        })
        entry["allocated_kg"] += item["quantity_kg"]
        entry["transport_cost_inr"] += item["transport_cost_inr"]
        entry["freshness_cost_inr"] += item["freshness_cost_inr"]
    for entry in commodity_totals.values():
        entry["transport_cost_inr"] = round(entry["transport_cost_inr"], 2)
        entry["freshness_cost_inr"] = round(entry["freshness_cost_inr"], 2)
        entry["modeled_cost_inr"] = round(entry["transport_cost_inr"] + entry["freshness_cost_inr"], 2)

    return {
        "status": "complete" if shipped_kg == total_demand else "partial",
        "shipped_kg": shipped_kg,
        "total_supply_kg": total_supply,
        "total_demand_kg": total_demand,
        "unfilled_demand_kg": total_demand - shipped_kg,
        "fulfillment_pct": round((shipped_kg / total_demand * 100) if total_demand else 100.0, 1),
        "transport_cost_inr": transport_cost,
        "freshness_cost_inr": freshness_cost,
        "total_cost_inr": round(transport_cost + freshness_cost, 2),
        "average_transit_hours": round(transit_weighted_hours / shipped_kg, 1) if shipped_kg else 0.0,
        "freshness_penalty_inr_per_kg_hour": penalty,
        "allocations": sorted(allocations, key=lambda item: (item["market_name"], item["farm_name"])),
        "market_shortfalls": [
            {"market_id": market["id"], "market_name": market["name"], "commodity": market["commodity"],
             "demand_kg": market["demand_kg"], "shipped_kg": shipped_by_market[market["id"]],
             "unfilled_kg": market["demand_kg"] - shipped_by_market[market["id"]]}
            for market in markets if market["demand_kg"] > shipped_by_market[market["id"]]
        ],
        "farm_remaining": [
            {"farm_id": farm["id"], "farm_name": farm["name"],
             "available_kg": farm["available_kg"], "allocated_kg": shipped_by_farm[farm["id"]],
             "remaining_kg": farm["available_kg"] - shipped_by_farm[farm["id"]]}
            for farm in farms if farm["available_kg"] > shipped_by_farm[farm["id"]]
        ],
        "lane_diagnostics": lane_diagnostics,
        "market_analysis": market_analysis,
        "commodity_analysis": sorted(commodity_totals.values(), key=lambda item: item["commodity"]),
        "optimization_explanation": {
            "objective": "maximize feasible shipped kilograms, then minimize transport cost plus freshness penalty",
            "formula_per_kg": "transport_cost_inr_per_kg + transit_hours * freshness_penalty_inr_per_kg_hour",
            "algorithm": "successive shortest augmenting paths with reduced-cost potentials",
            "constraints": ["farm supply", "market demand", "transport lane capacity", "commodity compatibility",
                            "minimum farm quality", "maximum market transit time"],
            "currency_precision": "costs are converted to integer paise per kilogram for deterministic optimization",
            "interpretation": "scenario objective totals use their own penalty assumptions and must not be compared as if they shared one price basis",
        },
        "assumptions": [
            "All quantities are integer kilograms.",
            "Only enabled lanes with matching commodities are considered.",
            "Farm quality and market transit limits are hard constraints.",
            "The objective minimizes transport cost plus the displayed freshness penalty after maximizing feasible flow.",
            "This is a planning recommendation, not a vehicle booking or live freight quote.",
        ],
    }
