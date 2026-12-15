import os
import unittest
from datetime import datetime, timezone
from unittest import mock

from . import viago_traffic as vt


def at(y, m, d, h, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=timezone.utc)


# 2026-01-01 = jeudi ; 02 = vendredi ; 03 = samedi ; 04 = dimanche
class TrafficFactorTests(unittest.TestCase):
    def test_compat_with_previous_rush_factor_values(self):
        self.assertEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 8)), 1.35)
        self.assertEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 13)), 1.0)
        self.assertEqual(vt.traffic_factor("foot", 5.0, at(2026, 1, 1, 8)), 1.0)
        self.assertEqual(vt.traffic_factor("motorcycle", 30.0, at(2026, 1, 1, 18)), 1.15)

    def test_naive_datetime_is_treated_as_utc(self):
        self.assertEqual(vt.traffic_factor("car", 30.0, datetime(2026, 1, 1, 8, 0)), 1.35)

    def test_fast_roads_and_unknown_speed_are_not_slowed(self):
        self.assertEqual(vt.traffic_factor("car", 90.0, at(2026, 1, 1, 8)), 1.0)
        self.assertEqual(vt.traffic_factor("car", None, at(2026, 1, 1, 8)), 1.0)
        self.assertEqual(vt.traffic_factor("car", float("nan"), at(2026, 1, 1, 8)), 1.0)

    def test_peaks_ramp_smoothly(self):
        self.assertLess(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 7, 0)), 1.35)
        self.assertGreater(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 7, 0)), 1.0)
        self.assertEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 3, 0)), 1.0)

    def test_friday_midday_and_weekend(self):
        self.assertGreater(vt.traffic_factor("car", 30.0, at(2026, 1, 2, 13)), 1.0)   # vendredi midi
        self.assertEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 13)), 1.0)     # jeudi midi
        self.assertLess(vt.traffic_factor("car", 30.0, at(2026, 1, 3, 18)),
                        vt.traffic_factor("car", 30.0, at(2026, 1, 1, 18)))           # samedi < semaine
        self.assertLess(vt.traffic_factor("car", 30.0, at(2026, 1, 4, 18)),
                        vt.traffic_factor("car", 30.0, at(2026, 1, 3, 18)))           # dimanche < samedi

    def test_env_switches(self):
        for name in ("VIAGO_RUSH_HOUR", "VIAGO_TRAFFIC"):
            with mock.patch.dict(os.environ, {name: "0"}):
                self.assertEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 8)), 1.0)
                self.assertIsNone(vt.summarize("car", 1500, 1200, at(2026, 1, 1, 8)))

    def test_intensity_scales_the_slowdown(self):
        with mock.patch.dict(os.environ, {"VIAGO_TRAFFIC_INTENSITY": "0.5"}):
            self.assertAlmostEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 8)), 1.175, places=6)
        with mock.patch.dict(os.environ, {"VIAGO_TRAFFIC_INTENSITY": "banane"}):
            self.assertEqual(vt.traffic_factor("car", 30.0, at(2026, 1, 1, 8)), 1.35)


class SummaryTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(vt.level_for(0.0), "fluide")
        self.assertEqual(vt.level_for(0.4), "dense")
        self.assertEqual(vt.level_for(1.0), "tres_dense")

    def test_summary_reports_delay(self):
        out = vt.summarize("car", 1500.0, 1200.0, at(2026, 1, 1, 8))
        self.assertEqual(out["level"], "tres_dense")
        self.assertEqual(out["delay_s"], 300)
        self.assertEqual(out["free_flow_s"], 1200)
        self.assertEqual(out["source"], "profile_estimate")

    def test_summary_none_for_foot_or_missing_duration(self):
        self.assertIsNone(vt.summarize("foot", 600.0, 600.0, at(2026, 1, 1, 8)))
        self.assertIsNone(vt.summarize("car", None, None, at(2026, 1, 1, 8)))

    def test_no_delay_when_free(self):
        out = vt.summarize("car", 1200.0, 1200.0, at(2026, 1, 1, 13))
        self.assertEqual(out["level"], "fluide")
        self.assertEqual(out["delay_s"], 0)
        self.assertNotIn("best_departure", out)

    def test_best_departure_after_the_evening_peak(self):
        tip = vt.best_departure("car", 3000.0, at(2026, 1, 1, 19, 30))
        self.assertIsNotNone(tip)
        self.assertGreaterEqual(tip["saves_min"], 5)
        self.assertGreater(tip["depart_in_min"], 0)

    def test_no_departure_tip_for_short_trips_or_foot(self):
        self.assertIsNone(vt.best_departure("car", 300.0, at(2026, 1, 1, 19, 30)))
        self.assertIsNone(vt.best_departure("foot", 3000.0, at(2026, 1, 1, 19, 30)))


if __name__ == "__main__":
    unittest.main()
