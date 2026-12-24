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
        self.assertEqual(result["schema_version"], 2)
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



    def test_legacy_v1_network_migrates_with_empty_advanced_collections(self):
        legacy = dict(self.network)
        legacy["schema_version"] = 1
        legacy.pop("lots", None)
        legacy.pop("vehicles", None)
        result = validate_network(legacy)
        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["lots"], [])
        self.assertEqual(result["vehicles"], [])

    def test_inventory_lot_cannot_exceed_farm_stock(self):
        self.network["lots"][0]["quantity_kg"] = self.network["farms"][0]["available_kg"] + 1
        with self.assertRaisesRegex(ValidationError, "exceed its available quantity"):
            validate_network(self.network)

    def test_inventory_lot_requires_timezone_aware_harvest_time(self):
        self.network["lots"][0]["harvested_at"] = "2026-12-23T06:00:00"
        with self.assertRaisesRegex(ValidationError, "include a timezone"):
            validate_network(self.network)

    def test_unsupported_schema_versions_are_rejected(self):
        self.network["schema_version"] = 3
        with self.assertRaisesRegex(ValidationError, "Unsupported network schema_version"):
            validate_network(self.network)

    def test_vehicle_storage_capability_must_match_legacy_flag(self):
        self.network["vehicles"][0]["storage_capability"] = "ambient"
        self.network["vehicles"][0]["refrigerated"] = True
        with self.assertRaisesRegex(ValidationError, "conflicts"):
            validate_network(self.network)

    def test_vehicle_capacity_must_be_positive(self):
        self.network["vehicles"][0]["capacity_kg"] = 0
        with self.assertRaisesRegex(ValidationError, "between 1"):
            validate_network(self.network)

    def test_market_sale_price_rejects_non_finite_values(self):
        self.network["markets"][0]["expected_sale_price_inr_per_kg"] = float("nan")
        with self.assertRaisesRegex(ValidationError, "between"):
            validate_network(self.network)

if __name__ == "__main__":
    unittest.main()
