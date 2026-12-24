import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class AdvancedPlanningUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.javascript = (WEB / "app.js").read_text(encoding="utf-8")

    def test_advanced_planning_view_has_required_controls(self):
        for element_id in ("view-advanced", "forecast-form", "add-lot-form", "add-vehicle-form", "perishable-results"):
            self.assertIn(f'id="{element_id}"', self.html)
        self.assertIn('data-view="advanced"', self.html)

    def test_advanced_actions_are_wired_to_the_api(self):
        for feature in ("runDemandForecast", "runPerishablePlan", "renderPerishableResult"):
            self.assertIn(feature, self.javascript)
        for endpoint in ("/api/forecast", "/api/perishability/optimize", "/api/planning/summary", "/api/lots", "/api/vehicles"):
            self.assertIn(endpoint, self.javascript)


if __name__ == "__main__":
    unittest.main()
