import json
import unittest
from pathlib import Path

from farm_market.perishability import optimize_perishable_network


DEMO = Path(__file__).resolve().parents[1] / "farm_market" / "data" / "demo_network.json"


class PerishabilityPlanningTests(unittest.TestCase):
    def setUp(self):
        self.network = json.loads(DEMO.read_text(encoding="utf-8"))
        self.planning_at = "2026-12-24T06:00:00Z"

    def test_lot_allocation_respects_supply_demand_lanes_and_fleet(self):
        result = optimize_perishable_network(self.network, planning_at=self.planning_at)
        self.assertGreater(result["allocated_kg"], 0)
        self.assertEqual(result["vehicle_unassigned_kg"], 0)
        self.assertEqual(result["allocated_kg"], result["vehicle_assigned_kg"])
        self.assertGreater(len(result["vehicle_assignments"]), 0)
        lot_quantities = {item["id"]: item["quantity_kg"] for item in self.network["lots"]}
        lane_capacities = {item["id"]: item["capacity_kg"] for item in self.network["lanes"]}
        market_demands = {item["id"]: item["demand_kg"] for item in self.network["markets"]}
        by_lot = {}
        by_lane = {}
        by_market = {}
        for allocation in result["allocations"]:
            by_lot[allocation["lot_id"]] = by_lot.get(allocation["lot_id"], 0) + allocation["quantity_kg"]
            by_lane[allocation["lane_id"]] = by_lane.get(allocation["lane_id"], 0) + allocation["quantity_kg"]
            by_market[allocation["market_id"]] = by_market.get(allocation["market_id"], 0) + allocation["quantity_kg"]
            self.assertGreaterEqual(allocation["remaining_shelf_life_at_arrival_hours"], 0)
        self.assertTrue(all(by_lot[key] <= lot_quantities[key] for key in by_lot))
        self.assertTrue(all(by_lane[key] <= lane_capacities[key] for key in by_lane))
        self.assertTrue(all(by_market[key] <= market_demands[key] for key in by_market))

    def test_chilled_lots_need_refrigerated_fleet(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        for vehicle in network["vehicles"]:
            vehicle["refrigerated"] = False
            vehicle["storage_capability"] = "ambient"
        result = optimize_perishable_network(network, planning_at=self.planning_at)
        tomato_diagnostics = [
            item for item in result["lot_route_diagnostics"]
            if item["lot_id"] == "lot-kanpur-tomato-001"
        ]
        self.assertTrue(tomato_diagnostics)
        self.assertTrue(all(not item["eligible"] for item in tomato_diagnostics))
        self.assertTrue(any("No enabled vehicle" in " ".join(item["reasons"]) for item in tomato_diagnostics))

    def test_expired_lot_is_excluded_from_shipping(self):
        result = optimize_perishable_network(self.network, planning_at="2027-01-10T06:00:00Z")
        tomato = [item for item in result["lot_route_diagnostics"] if item["lot_id"] == "lot-kanpur-tomato-001"]
        self.assertTrue(tomato)
        self.assertTrue(all("expired" in " ".join(item["reasons"]).lower() for item in tomato))
        self.assertFalse(any(item["lot_id"] == "lot-kanpur-tomato-001" for item in result["allocations"]))

    def test_market_maximum_transit_time_excludes_route(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        network["markets"][0]["max_transit_hours"] = 1
        result = optimize_perishable_network(network, planning_at=self.planning_at)
        delhi_wheat = next(
            item for item in result["lot_route_diagnostics"]
            if item["lot_id"] == "lot-agra-wheat-001" and item["lane_id"] == "lane-agra-delhi-wheat"
        )
        self.assertFalse(delhi_wheat["eligible"])
        self.assertIn("market maximum", " ".join(delhi_wheat["reasons"]))

    def test_invalid_planning_timestamp_and_penalty_are_rejected(self):
        for kwargs in (
            {"planning_at": "not-a-date"},
            {"planning_at": "2026-12-24T06:00:00"},
            {"freshness_penalty_inr_per_kg_hour": float("nan")},
            {"freshness_penalty_inr_per_kg_hour": True},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                optimize_perishable_network(self.network, **kwargs)

    def test_missing_market_sale_price_hides_financial_projection(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        for market in network["markets"]:
            market["expected_sale_price_inr_per_kg"] = 0
        result = optimize_perishable_network(network, planning_at=self.planning_at)
        self.assertFalse(result["financial_projection_available"])
        self.assertIsNone(result["projected_margin_inr"])



    def test_fleet_shortfall_is_reported_and_margin_is_suppressed(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        for vehicle in network["vehicles"]:
            vehicle["capacity_kg"] = 100
            vehicle["available_trips"] = 1
        result = optimize_perishable_network(network, planning_at=self.planning_at)
        self.assertGreater(result["vehicle_unassigned_kg"], 0)
        self.assertEqual(result["status"], "fleet_shortfall")
        self.assertFalse(result["financial_projection_available"])
        self.assertIsNone(result["projected_margin_inr"])
        self.assertTrue(any(item["fleet_unassigned_kg"] > 0 for item in result["fleet_shortfalls"]))


    def test_frozen_lot_requires_freezer_capable_vehicle(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        network["farms"][0]["available_kg"] += 100
        network["lots"].append({
            "id": "lot-frozen-wheat-001", "farm_id": "farm-agra-wheat", "commodity": "wheat",
            "quantity_kg": 100, "harvested_at": self.planning_at, "shelf_life_hours": 200,
            "quality_score": 94, "quality_decay_points_per_day": 0.1,
            "required_storage": "frozen", "procurement_cost_inr_per_kg": 20,
        })
        network["vehicles"] = [item for item in network["vehicles"] if item["storage_capability"] != "frozen"]
        result = optimize_perishable_network(network, planning_at=self.planning_at)
        diagnostics = [item for item in result["lot_route_diagnostics"] if item["lot_id"] == "lot-frozen-wheat-001"]
        self.assertTrue(diagnostics)
        self.assertTrue(all(not item["eligible"] for item in diagnostics))
        self.assertTrue(any("No enabled vehicle" in " ".join(item["reasons"]) for item in diagnostics))

if __name__ == "__main__":
    unittest.main()
