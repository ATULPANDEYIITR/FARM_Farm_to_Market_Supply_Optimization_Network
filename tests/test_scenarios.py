import json
import unittest
from pathlib import Path

from farm_market.scenarios import compare_scenarios


DEMO = Path(__file__).resolve().parents[1] / "farm_market" / "data" / "demo_network.json"


class ScenarioComparisonTests(unittest.TestCase):
    def setUp(self):
        self.network = json.loads(DEMO.read_text(encoding="utf-8"))

    def test_scenarios_share_a_network_and_expose_comparable_metrics(self):
        result = compare_scenarios(self.network, [0, 0.02, 0.1, 0.5])
        self.assertEqual(result["baseline_scenario_id"], "S1")
        self.assertEqual(len(result["scenarios"]), 4)
        baseline = result["scenarios"][0]
        self.assertEqual(baseline["changed_lane_count_vs_baseline"], 0)
        self.assertEqual(baseline["shipped_kg"], 32600)
        for scenario in result["scenarios"]:
            self.assertGreaterEqual(scenario["fulfillment_pct"], 0)
            self.assertGreaterEqual(scenario["transport_cost_inr"], 0)
            self.assertIn("average_transit_hours", scenario)
            self.assertIn("allocations", scenario)
        self.assertTrue(any("must not be compared" in note for note in result["comparison_guidance"]))
        self.assertGreater(result["scenarios"][-1]["changed_lane_count_vs_baseline"], 0)

    def test_scenario_count_is_bounded(self):
        for values in ([], [0], list(range(9))):
            with self.subTest(values=values), self.assertRaises(ValueError):
                compare_scenarios(self.network, values)

    def test_duplicate_boolean_and_non_finite_penalties_are_rejected(self):
        for values in ([0, 0], [0, True], [0, float("nan")], [0, float("inf")], [0, 100.01], [0.00001, 0.00002]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                compare_scenarios(self.network, values)

    def test_scenario_input_must_be_an_array(self):
        with self.assertRaisesRegex(ValueError, "array"):
            compare_scenarios(self.network, "0,0.2")


if __name__ == "__main__":
    unittest.main()
