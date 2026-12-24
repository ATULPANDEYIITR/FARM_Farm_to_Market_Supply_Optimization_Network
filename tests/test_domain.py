import json
import unittest
from pathlib import Path

from farm_market.domain import ValidationError, validate_network


DEMO = Path(__file__).resolve().parents[1] / "farm_market" / "data" / "demo_network.json"


class DomainValidationTests(unittest.TestCase):
    def setUp(self):
        self.network = json.loads(DEMO.read_text(encoding="utf-8"))

    def test_demo_network_is_valid_and_normalized(self):
        result = validate_network(self.network)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(len(result["farms"]), 5)
        self.assertEqual(len(result["markets"]), 10)
        self.assertEqual(len(result["lanes"]), 11)

    def test_duplicate_farm_id_is_rejected(self):
        self.network["farms"].append(dict(self.network["farms"][0]))
        with self.assertRaisesRegex(ValidationError, "Duplicate farm id"):
            validate_network(self.network)

    def test_unknown_lane_endpoint_is_rejected(self):
        self.network["lanes"][0]["farm_id"] = "missing-farm"
        with self.assertRaisesRegex(ValidationError, "unknown farm"):
            validate_network(self.network)

    def test_boolean_is_not_accepted_as_quantity(self):
        self.network["farms"][0]["available_kg"] = True
        with self.assertRaisesRegex(ValidationError, "whole number"):
            validate_network(self.network)

    def test_invalid_identifier_is_rejected(self):
        self.network["farms"][0]["id"] = "Farm Name With Spaces"
        with self.assertRaisesRegex(ValidationError, "lowercase letters"):
            validate_network(self.network)

    def test_nan_cost_is_rejected(self):
        self.network["lanes"][0]["cost_inr_per_kg"] = float("nan")
        with self.assertRaisesRegex(ValidationError, "between"):
            validate_network(self.network)

    def test_missing_required_arrays_are_rejected(self):
        with self.assertRaisesRegex(ValidationError, "arrays"):
            validate_network({"farms": [], "markets": []})


if __name__ == "__main__":
    unittest.main()
