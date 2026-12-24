import json
import tempfile
import unittest
from pathlib import Path

from farm_market.domain import ValidationError
from farm_market.store import NetworkStore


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


if __name__ == "__main__":
    unittest.main()
