import unittest
from pathlib import Path
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


class InterfaceParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.assets = []
        self.external_assets = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        asset = values.get("src") if tag == "script" else values.get("href") if tag == "link" else None
        if asset:
            self.assets.append(asset)
            if asset.startswith(("http://", "https://", "//")):
                self.external_assets.append(asset)


class WebAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.javascript = (WEB / "app.js").read_text(encoding="utf-8")
        cls.styles = (WEB / "styles.css").read_text(encoding="utf-8")
        cls.parser = InterfaceParser()
        cls.parser.feed(cls.html)

    def test_html_has_no_duplicate_ids(self):
        self.assertEqual(len(self.parser.ids), len(set(self.parser.ids)))

    def test_all_referenced_assets_exist_locally(self):
        self.assertIn("/styles.css", self.parser.assets)
        self.assertIn("/app.js", self.parser.assets)
        for asset in self.parser.assets:
            self.assertTrue((WEB / asset.lstrip("/")).is_file(), asset)

    def test_application_does_not_load_external_assets(self):
        self.assertEqual(self.parser.external_assets, [])

    def test_advanced_controls_have_ui_and_event_handlers(self):
        for action in ("run-scenarios", "export-plan", "run-optimizer"):
            self.assertIn(f'data-action="{action}"', self.html)
        for feature in ("runScenarios", "downloadPlanCsv", "saveRecordEdit", "deleteRecord", "renderActivity", "select-farm", "select-market"):
            self.assertIn(feature, self.javascript)

    def test_layout_supports_mobile_and_reduced_motion(self):
        self.assertIn("@media(max-width:620px)", self.styles)
        self.assertIn("prefers-reduced-motion:reduce", self.styles)

    def test_record_editor_and_audit_timeline_are_present(self):
        self.assertIn('id="edit-dialog"', self.html)
        self.assertIn('id="activity-list"', self.html)
        self.assertIn("/api/audit", self.javascript)



    def test_advanced_planning_workspace_has_fleet_lot_and_forecast_controls(self):
        for element_id in ("view-advanced", "forecast-form", "add-lot-form", "add-vehicle-form", "perishable-results"):
            self.assertIn(f'id="{element_id}"', self.html)
        self.assertIn('data-view="advanced"', self.html)
        for feature in ("runDemandForecast", "runPerishablePlan", "renderPerishableResult", "planning/summary"):
            self.assertIn(feature, self.javascript)

if __name__ == "__main__":
    unittest.main()
