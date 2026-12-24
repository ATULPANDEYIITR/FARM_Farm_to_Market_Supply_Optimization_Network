import json
import tempfile
import unittest
from pathlib import Path

from farm_market.domain import ValidationError
from farm_market.store import NetworkStore, RecordConflict, RecordNotFound


SEED = Path(__file__).resolve().parents[1] / "farm_market" / "data" / "demo_network.json"


class StoreTests(unittest.TestCase):
    def test_seed_is_copied_and_edits_persist(self):
        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "nested" / "network.json"
            store = NetworkStore(data_file, SEED)
            self.assertTrue(data_file.exists())
            original_count = len(store.get()["farms"])
            store.add("farms", {"id": "farm-test", "name": "Test Farm", "region": "Test Region", "commodity": "grain", "available_kg": 120, "quality_score": 90})
            reloaded = NetworkStore(data_file, SEED)
            self.assertEqual(len(reloaded.get()["farms"]), original_count + 1)
            self.assertEqual(reloaded.get()["farms"][-1]["id"], "farm-test")

    def test_failed_write_does_not_replace_in_memory_state(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            before = store.get()
            with self.assertRaises(ValidationError):
                store.add("farms", {"id": "bad id", "name": "Bad", "region": "X", "commodity": "grain", "available_kg": 5, "quality_score": 90})
            self.assertEqual(store.get(), before)

    def test_reset_restores_demo_seed(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            store.add("farms", {"id": "farm-extra", "name": "Extra", "region": "X", "commodity": "grain", "available_kg": 5, "quality_score": 90})
            result = store.reset()
            self.assertEqual(len(result["farms"]), 5)
            self.assertFalse(any(item["id"] == "farm-extra" for item in result["farms"]))



    def test_update_validates_and_persists_editable_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "network.json"
            store = NetworkStore(data_file, SEED)
            updated = store.update("farms", "farm-agra-wheat", {"available_kg": 13000, "quality_score": 95})
            self.assertEqual(updated["available_kg"], 13000)
            reloaded = NetworkStore(data_file, SEED)
            farm = next(item for item in reloaded.get()["farms"] if item["id"] == "farm-agra-wheat")
            self.assertEqual(farm["quality_score"], 95)

    def test_update_rejects_identity_and_unknown_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            with self.assertRaises(ValidationError):
                store.update("farms", "farm-agra-wheat", {"id": "farm-renamed"})
            with self.assertRaises(ValidationError):
                store.update("farms", "farm-agra-wheat", {"internal_cost": 5})
            with self.assertRaises(RecordNotFound):
                store.update("farms", "missing-farm", {"available_kg": 5})

    def test_deletion_requires_linked_lanes_to_be_removed_first(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            with self.assertRaises(RecordConflict):
                store.remove("farms", "farm-agra-wheat")
            store.remove("lanes", "lane-agra-delhi-wheat")
            store.remove("lanes", "lane-agra-lucknow-wheat")
            store.remove("lots", "lot-agra-wheat-001")
            removed = store.remove("farms", "farm-agra-wheat")
            self.assertEqual(removed["id"], "farm-agra-wheat")
            self.assertFalse(any(item["id"] == "farm-agra-wheat" for item in store.get()["farms"]))

    def test_delete_unknown_record_returns_not_found(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            with self.assertRaises(RecordNotFound):
                store.remove("lanes", "missing-lane")


    def test_lane_reassignment_validates_new_references(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            updated = store.update("lanes", "lane-kanpur-kanpur-tomato", {"market_id": "market-lucknow-tomato"})
            self.assertEqual(updated["market_id"], "market-lucknow-tomato")
            before = store.get()
            with self.assertRaises(ValidationError):
                store.update("lanes", "lane-kanpur-kanpur-tomato", {"farm_id": "missing-farm"})
            self.assertEqual(store.get(), before)


    def test_lots_and_vehicles_can_be_created_updated_and_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            store.add("farms", {"id": "farm-lot-test", "name": "Lot Test Farm", "region": "Test", "commodity": "rice", "available_kg": 100, "quality_score": 90})
            lot = {
                "id": "lot-extra", "farm_id": "farm-lot-test", "commodity": "rice",
                "quantity_kg": 100, "harvested_at": "2026-12-24T00:00:00Z",
                "shelf_life_hours": 720, "quality_score": 94,
                "quality_decay_points_per_day": 0.1, "required_storage": "ambient",
                "procurement_cost_inr_per_kg": 20,
            }
            store.add("lots", lot)
            updated_lot = store.update("lots", "lot-extra", {"quantity_kg": 90})
            self.assertEqual(updated_lot["quantity_kg"], 90)
            vehicle = {
                "id": "vehicle-extra", "name": "Test Carrier", "capacity_kg": 1000,
                "cost_per_km_inr": 15, "fixed_cost_per_trip_inr": 100,
                "available_trips": 5, "max_distance_km": 300,
                "max_transit_hours": 24, "refrigerated": False, "enabled": True,
            }
            store.add("vehicles", vehicle)
            updated_vehicle = store.update("vehicles", "vehicle-extra", {"available_trips": 4})
            self.assertEqual(updated_vehicle["available_trips"], 4)
            store.remove("vehicles", "vehicle-extra")
            store.remove("lots", "lot-extra")
            self.assertFalse(any(item["id"] == "vehicle-extra" for item in store.get()["vehicles"]))
            self.assertFalse(any(item["id"] == "lot-extra" for item in store.get()["lots"]))

    def test_vehicle_storage_capability_update_synchronizes_legacy_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            updated = store.update("vehicles", "vehicle-chilled-01", {"storage_capability": "ambient"})
            self.assertEqual(updated["storage_capability"], "ambient")
            self.assertFalse(updated["refrigerated"])
            updated = store.update("vehicles", "vehicle-chilled-01", {"storage_capability": "frozen"})
            self.assertEqual(updated["storage_capability"], "frozen")
            self.assertTrue(updated["refrigerated"])

    def test_farm_cannot_be_deleted_while_inventory_lot_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            store = NetworkStore(Path(directory) / "network.json", SEED)
            store.remove("lanes", "lane-agra-delhi-wheat")
            store.remove("lanes", "lane-agra-lucknow-wheat")
            with self.assertRaises(RecordConflict):
                store.remove("farms", "farm-agra-wheat")


    def test_existing_v1_workspace_is_persisted_as_v2_on_load(self):
        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "network.json"
            legacy = json.loads(SEED.read_text(encoding="utf-8"))
            legacy["schema_version"] = 1
            legacy.pop("lots", None)
            legacy.pop("vehicles", None)
            data_file.write_text(json.dumps(legacy), encoding="utf-8")
            store = NetworkStore(data_file, SEED)
            persisted = json.loads(data_file.read_text(encoding="utf-8"))
            self.assertEqual(store.get()["schema_version"], 2)
            self.assertEqual(persisted["schema_version"], 2)
            self.assertEqual(persisted["lots"], [])
            self.assertEqual(persisted["vehicles"], [])

if __name__ == "__main__":
    unittest.main()
