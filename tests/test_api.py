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

    def request(self, path, payload=None, headers=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(self.base_url + path, data=data, headers=headers or {}, method="GET" if payload is None else "POST")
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


if __name__ == "__main__":
    unittest.main()
