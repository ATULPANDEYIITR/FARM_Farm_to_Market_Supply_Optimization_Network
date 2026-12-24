import json
import unittest
from pathlib import Path

from farm_market.optimizer import optimize_network

DEMO = Path(__file__).resolve().parents[1] / "farm_market" / "data" / "demo_network.json"


def small_network():
    return {
        "farms": [
            {"id": "farm-one", "name": "Farm One", "region": "North", "commodity": "grain", "available_kg": 5, "quality_score": 95},
            {"id": "farm-two", "name": "Farm Two", "region": "South", "commodity": "grain", "available_kg": 5, "quality_score": 95},
        ],
        "markets": [
            {"id": "market-one", "name": "Market One", "region": "City A", "commodity": "grain", "demand_kg": 5, "min_quality_score": 90, "max_transit_hours": 24},
            {"id": "market-two", "name": "Market Two", "region": "City B", "commodity": "grain", "demand_kg": 5, "min_quality_score": 90, "max_transit_hours": 24},
        ],
        "lanes": [
            {"id": "lane-one", "farm_id": "farm-one", "market_id": "market-one", "cost_inr_per_kg": 1.0, "capacity_kg": 5, "transit_hours": 1, "enabled": True},
            {"id": "lane-two", "farm_id": "farm-one", "market_id": "market-two", "cost_inr_per_kg": 2.0, "capacity_kg": 5, "transit_hours": 2, "enabled": True},
            {"id": "lane-three", "farm_id": "farm-two", "market_id": "market-one", "cost_inr_per_kg": 1.1, "capacity_kg": 5, "transit_hours": 2, "enabled": True},
        ],
    }


class OptimizerTests(unittest.TestCase):
    def test_demo_network_returns_consistent_partial_plan(self):
        result = optimize_network(json.loads(DEMO.read_text(encoding="utf-8")))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["shipped_kg"], 32600)
        self.assertEqual(result["unfilled_demand_kg"], 1700)
        self.assertEqual(result["shipped_kg"] + result["unfilled_demand_kg"], result["total_demand_kg"])
        self.assertGreater(result["total_cost_inr"], 0)
        self.assertEqual(len(result["lane_diagnostics"]), 10)
        self.assertEqual(len(result["market_analysis"]), 10)
        self.assertTrue(all(item["eligible"] for item in result["lane_diagnostics"]))
        self.assertIn("optimization_explanation", result)

    def test_residual_edges_allow_global_rerouting(self):
        result = optimize_network(small_network(), freshness_penalty_inr_per_kg_hour=0)
        self.assertEqual(result["shipped_kg"], 10)
        allocations = {(item["farm_id"], item["market_id"]): item["quantity_kg"] for item in result["allocations"]}
        self.assertEqual(allocations, {("farm-one", "market-two"): 5, ("farm-two", "market-one"): 5})
        self.assertEqual(result["transport_cost_inr"], 15.5)

    def test_quality_and_transit_constraints_exclude_lane(self):
        network = small_network()
        network["farms"][0]["quality_score"] = 70
        network["farms"][1]["quality_score"] = 70
        network["lanes"][1]["transit_hours"] = 40
        result = optimize_network(network, freshness_penalty_inr_per_kg_hour=0)
        self.assertEqual(result["shipped_kg"], 0)
        self.assertEqual(result["unfilled_demand_kg"], 10)

    def test_commodity_mismatch_is_not_allocated(self):
        network = small_network()
        network["markets"][0]["commodity"] = "rice"
        result = optimize_network(network, freshness_penalty_inr_per_kg_hour=0)
        self.assertEqual(result["shipped_kg"], 5)

    def test_lane_capacity_and_disabled_lanes_are_respected(self):
        network = small_network()
        network["lanes"][0]["capacity_kg"] = 2
        network["lanes"][1]["enabled"] = False
        result = optimize_network(network, freshness_penalty_inr_per_kg_hour=0)
        self.assertEqual(result["shipped_kg"], 5)
        self.assertEqual(result["unfilled_demand_kg"], 5)
        self.assertTrue(all(item["quantity_kg"] <= 5 for item in result["allocations"]))

    def test_invalid_freshness_penalty_is_rejected(self):
        for value in (-1, True, float("nan")):
            with self.assertRaises(ValueError):
                optimize_network(small_network(), freshness_penalty_inr_per_kg_hour=value)

    def test_zero_demand_is_fully_fulfilled(self):
        network = small_network()
        for market in network["markets"]:
            market["demand_kg"] = 0
        result = optimize_network(network)
        self.assertEqual(result["fulfillment_pct"], 100.0)
        self.assertEqual(result["shipped_kg"], 0)



    def test_lane_diagnostics_explain_disabled_route(self):
        network = json.loads(DEMO.read_text(encoding="utf-8"))
        network["lanes"][0]["enabled"] = False
        result = optimize_network(network)
        diagnostic = next(item for item in result["lane_diagnostics"] if item["lane_id"] == "lane-agra-delhi-wheat")
        self.assertFalse(diagnostic["eligible"])
        self.assertIn("Lane is disabled.", diagnostic["reasons"])

if __name__ == "__main__":
    unittest.main()
