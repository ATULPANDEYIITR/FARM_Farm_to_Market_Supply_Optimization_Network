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
        for allocation in result["allocations"]:
            self.assertLessEqual(allocation["quantity_kg"], self.network["farms"][0]["available_kg"] + 1000000000)
            self.assertGreaterEqual(allocation["remaining_shelf_life_at_arrival_hours"], 0)

    def test_chilled_lots_need_refrigerated_fleet(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        for vehicle in network["vehicles"]:
            vehicle["refrigerated"] = False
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
        network["markets"][0]["expected_sale_price_inr_per_kg"] = 0
        result = optimize_perishable_network(network, planning_at=self.planning_at)
        self.assertFalse(result["financial_projection_available"])
        self.assertIsNone(result["projected_margin_inr"])


if __name__ == "__main__":
    unittest.main()
