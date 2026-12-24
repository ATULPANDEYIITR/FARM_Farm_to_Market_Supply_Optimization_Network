import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CliSafetyTests(unittest.TestCase):
    def test_non_loopback_bind_requires_explicit_opt_in(self):
        env = dict(os.environ)
        env.pop("FARM_ALLOW_REMOTE", None)
        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "serve", "--host", "0.0.0.0", "--port", "8765"],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Refusing remote binding", result.stderr)

    def test_invalid_port_is_rejected(self):
        env = dict(os.environ)
        env.pop("FARM_ALLOW_REMOTE", None)
        result = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "serve", "--host", "127.0.0.1", "--port", "70000"],
            cwd=ROOT, env=env, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("between 1 and 65535", result.stderr)



    def test_perishable_optimize_command_emits_fleet_aware_json(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["FARM_DATA_FILE"] = str(Path(directory) / "network.json")
            result = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "perishable-optimize", "--planning-at", "2026-12-24T06:00:00Z"],
                cwd=ROOT, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertGreater(payload["allocated_kg"], 0)
            self.assertIn("vehicle_unassigned_kg", payload)
            self.assertIn("fleet_shortfalls", payload)

    def test_check_command_reports_version_two_planning_resources(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ)
            env["FARM_DATA_FILE"] = str(Path(directory) / "network.json")
            result = subprocess.run(
                [sys.executable, str(ROOT / "main.py"), "check"],
                cwd=ROOT, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["schema_version"], 2)
            self.assertEqual(payload["inventory_lots"], 5)
            self.assertEqual(payload["fleet_vehicles"], 5)
            self.assertIn("perishable_plan_status", payload)

if __name__ == "__main__":
    unittest.main()
