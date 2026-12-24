import unittest

from farm_market.forecast import forecast_demand


class DemandForecastTests(unittest.TestCase):
    def setUp(self):
        self.observations = [
            {"period": "W1", "demand_kg": 100},
            {"period": "W2", "demand_kg": 110},
            {"period": "W3", "demand_kg": 120},
            {"period": "W4", "demand_kg": 130},
        ]

    def test_damped_trend_forecasts_increasing_demand(self):
        result = forecast_demand(self.observations, horizon_periods=3, window=4)
        self.assertEqual(len(result["forecasts"]), 3)
        self.assertGreater(result["forecasts"][0]["forecast_demand_kg"], 130)
        self.assertEqual(result["forecasts"][0]["planning_low_kg"], result["forecasts"][0]["planning_high_kg"])
        self.assertIn("not calibrated", " ".join(result["caveats"]))

    def test_forecast_is_non_negative_for_declining_series(self):
        observations = [
            {"period": "P1", "demand_kg": 40},
            {"period": "P2", "demand_kg": 20},
            {"period": "P3", "demand_kg": 5},
            {"period": "P4", "demand_kg": 0},
        ]
        result = forecast_demand(observations, horizon_periods=6)
        self.assertTrue(all(item["forecast_demand_kg"] >= 0 for item in result["forecasts"]))

    def test_forecast_rejects_short_series_invalid_horizon_and_duplicate_periods(self):
        with self.assertRaises(ValueError):
            forecast_demand(self.observations[:2])
        with self.assertRaises(ValueError):
            forecast_demand(self.observations, horizon_periods=13)
        duplicated = self.observations + [{"period": "W4", "demand_kg": 10}]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            forecast_demand(duplicated)

    def test_forecast_rejects_non_finite_or_negative_demand(self):
        for value in (-1, float("nan"), float("inf"), True):
            observations = list(self.observations)
            observations[0] = {"period": "W1", "demand_kg": value}
            with self.subTest(value=value), self.assertRaises(ValueError):
                forecast_demand(observations)


if __name__ == "__main__":
    unittest.main()
