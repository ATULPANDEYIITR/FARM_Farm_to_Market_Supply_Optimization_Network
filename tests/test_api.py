import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer

from farm_market.server import create_handler
from farm_market.store import NetworkStore


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "farm_market" / "data" / "demo_network.json"
WEB = ROOT / "web"


class ApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.store = NetworkStore(Path(cls.temporary.name) / "network.json", SEED)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(cls.store, WEB))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.temporary.cleanup()

    def setUp(self):
        self.store.reset()

    def request(self, path, payload=None, headers=None, method=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers or {}, method=method or ("GET" if payload is None else "POST"))
        try:
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def test_health_and_dashboard(self):
        status, _, body = self.request("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "ok")
        status, _, body = self.request("/api/dashboard")
        self.assertEqual(status, 200)
        dashboard = json.loads(body)
        self.assertEqual(dashboard["farms"], 5)
        self.assertEqual(dashboard["markets"], 10)

    def test_optimization_endpoint(self):
        status, headers, body = self.request("/api/optimize", {}, {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(json.loads(body)["shipped_kg"], 32600)

    def test_invalid_record_returns_json_400(self):
        payload = {"id": "bad id", "name": "Broken", "region": "X", "commodity": "grain", "available_kg": 100, "quality_score": 90}
        status, headers, body = self.request("/api/farms", payload, {"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("application/json", headers.get("Content-Type", ""))
        self.assertIn("id must", json.loads(body)["error"])

    def test_add_farm_market_and_lane(self):
        farm = {"id": "farm-api", "name": "API Rice Farm", "region": "Test Region", "commodity": "rice", "available_kg": 100, "quality_score": 96}
        market = {"id": "market-api", "name": "API Rice Market", "region": "Test City", "commodity": "rice", "demand_kg": 80, "min_quality_score": 90, "max_transit_hours": 12}
        lane = {"id": "lane-api", "farm_id": "farm-api", "market_id": "market-api", "cost_inr_per_kg": 2.5, "capacity_kg": 100, "transit_hours": 4, "enabled": True}
        for endpoint, record in (("/api/farms", farm), ("/api/markets", market), ("/api/lanes", lane)):
            status, _, _ = self.request(endpoint, record, {"Content-Type": "application/json"})
            self.assertEqual(status, 201)
        status, _, body = self.request("/api/optimize", {}, {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        result = json.loads(body)
        rice_lane = next(item for item in result["allocations"] if item["lane_id"] == "lane-api")
        self.assertEqual(rice_lane["quantity_kg"], 80)

    def test_invalid_optimization_parameter_returns_400(self):
        status, _, body = self.request("/api/optimize", {"freshness_penalty_inr_per_kg_hour": "fast"}, {"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertIn("Freshness penalty", json.loads(body)["error"])

    def test_origin_mismatch_is_rejected(self):
        status, _, body = self.request("/api/reset", {}, {"Content-Type": "application/json", "Origin": "https://attacker.invalid"})
        self.assertEqual(status, 403)
        self.assertIn("Cross-origin", json.loads(body)["error"])

    def test_unsupported_static_path_is_not_served(self):
        status, _, body = self.request("/../farm_market/domain.py")
        self.assertEqual(status, 404)
        self.assertIn("not found", json.loads(body)["error"].lower())

    def test_wrong_content_type_is_rejected(self):
        status, _, body = self.request("/api/optimize", {}, {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertIn("application/json", json.loads(body)["error"])



    def test_scenario_comparison_endpoint(self):
        status, _, body = self.request(
            "/api/scenarios",
            {"freshness_penalties": [0, 0.02, 0.1]},
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(len(result["scenarios"]), 3)
        self.assertEqual(result["baseline_scenario_id"], "S1")

    def test_scenario_endpoint_rejects_invalid_penalties(self):
        status, _, body = self.request(
            "/api/scenarios",
            {"freshness_penalties": [0, 0]},
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertIn("unique", json.loads(body)["error"])

    def test_patch_and_delete_record_endpoints(self):
        farm = {"id": "farm-lifecycle", "name": "Lifecycle Farm", "region": "Test", "commodity": "rice", "available_kg": 500, "quality_score": 95}
        status, _, body = self.request("/api/farms", farm, {"Content-Type": "application/json"})
        self.assertEqual(status, 201)
        self.assertTrue(json.loads(body)["audit_recorded"])
        status, _, body = self.request(
            "/api/farms/farm-lifecycle",
            {"available_kg": 450, "quality_score": 96},
            {"Content-Type": "application/json"},
            method="PATCH",
        )
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["audit_recorded"])
        self.assertEqual(json.loads(body)["record"]["available_kg"], 450)
        status, _, body = self.request("/api/farms/farm-lifecycle", method="DELETE")
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["audit_recorded"])

    def test_delete_referenced_farm_returns_conflict(self):
        status, _, body = self.request("/api/farms/farm-agra-wheat", method="DELETE")
        self.assertEqual(status, 409)
        self.assertIn("referenced", json.loads(body)["error"])

    def test_audit_endpoint_returns_recent_mutation_events(self):
        farm = {"id": "farm-audit", "name": "Audit Farm", "region": "Test", "commodity": "rice", "available_kg": 100, "quality_score": 90}
        self.request("/api/farms", farm, {"Content-Type": "application/json"})
        status, _, body = self.request("/api/audit?limit=10")
        self.assertEqual(status, 200)
        events = json.loads(body)["events"]
        self.assertTrue(any(event["action"] == "create" and event["resource_id"] == "farm-audit" for event in events))


    def test_csv_export_returns_a_download_with_expected_columns(self):
        status, headers, body = self.request("/api/exports/plan.csv")
        self.assertEqual(status, 200)
        self.assertIn("text/csv", headers.get("Content-Type", ""))
        self.assertIn("attachment; filename=", headers.get("Content-Disposition", ""))
        self.assertIn(b"lane_id,farm_id,farm_name,market_id,market_name,commodity", body)
        self.assertIn(b"quantity_kg", body)

    def test_csv_export_blocks_spreadsheet_formula_injection(self):
        status, _, _ = self.request(
            "/api/farms/farm-agra-wheat",
            {"name": "=HYPERLINK(\"https://attacker.invalid\",\"click\")"},
            {"Content-Type": "application/json"},
            method="PATCH",
        )
        self.assertEqual(status, 200)
        status, _, body = self.request("/api/exports/plan.csv")
        self.assertEqual(status, 200)
        self.assertIn(b"'=HYPERLINK", body)

    def test_csv_export_rejects_invalid_freshness_penalty(self):
        status, _, body = self.request("/api/exports/plan.csv?freshness_penalty_inr_per_kg_hour=fast")
        self.assertEqual(status, 400)
        self.assertIn("numeric", json.loads(body)["error"])


    def test_forecast_endpoint_returns_planning_baseline(self):
        status, _, body = self.request(
            "/api/forecast",
            {"observations": [
                {"period": "W1", "demand_kg": 100},
                {"period": "W2", "demand_kg": 110},
                {"period": "W3", "demand_kg": 120},
                {"period": "W4", "demand_kg": 130},
            ], "horizon_periods": 2, "window": 4},
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(len(result["forecasts"]), 2)
        self.assertEqual(result["method"], "weighted moving average with damped linear trend")

    def test_perishability_optimizer_reports_lots_and_vehicle_assignments(self):
        status, _, body = self.request(
            "/api/perishability/optimize",
            {"planning_at": "2026-12-24T06:00:00Z", "freshness_penalty_inr_per_kg_hour": 0.02},
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertGreater(result["allocated_kg"], 0)
        self.assertGreater(len(result["vehicle_assignments"]), 0)
        self.assertEqual(result["vehicle_unassigned_kg"], 0)
        self.assertIn("fleet_operating_cost_inr", result)

    def test_planning_summary_exposes_expiry_and_fleet_capacity(self):
        status, _, body = self.request("/api/planning/summary")
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["inventory_lot_count"], 5)
        self.assertEqual(result["vehicle_count"], 5)
        self.assertGreater(result["available_trip_capacity_kg"], 0)

    def test_lot_and_vehicle_api_lifecycle(self):
        farm = {"id": "farm-api-lot", "name": "API Lot Farm", "region": "Test", "commodity": "rice", "available_kg": 100, "quality_score": 92}
        status, _, _ = self.request("/api/farms", farm, {"Content-Type": "application/json"})
        self.assertEqual(status, 201)
        lot = {
            "id": "lot-api-extra", "farm_id": "farm-api-lot", "commodity": "rice",
            "quantity_kg": 50, "harvested_at": "2026-12-24T00:00:00Z",
            "shelf_life_hours": 720, "quality_score": 90,
            "quality_decay_points_per_day": 0.1, "required_storage": "ambient",
            "procurement_cost_inr_per_kg": 19,
        }
        status, _, body = self.request("/api/lots", lot, {"Content-Type": "application/json"})
        self.assertEqual(status, 201)
        self.assertTrue(json.loads(body)["audit_recorded"])
        status, _, body = self.request("/api/lots/lot-api-extra", {"quantity_kg": 40}, {"Content-Type": "application/json"}, method="PATCH")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["record"]["quantity_kg"], 40)
        status, _, _ = self.request("/api/lots/lot-api-extra", method="DELETE")
        self.assertEqual(status, 200)
        vehicle = {
            "id": "vehicle-api-extra", "name": "API Carrier", "capacity_kg": 1000,
            "cost_per_km_inr": 12, "fixed_cost_per_trip_inr": 100,
            "available_trips": 3, "max_distance_km": 300,
            "max_transit_hours": 24, "refrigerated": False, "storage_capability": "ambient", "enabled": True,
        }
        status, _, body = self.request("/api/vehicles", vehicle, {"Content-Type": "application/json"})
        self.assertEqual(status, 201)
        status, _, body = self.request("/api/vehicles/vehicle-api-extra", method="DELETE")
        self.assertEqual(status, 200)

if __name__ == "__main__":
    unittest.main()
