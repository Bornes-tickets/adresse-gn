import os
import tempfile
import unittest
from datetime import datetime, timezone
from unittest import mock

from . import viago_traffic as vt
from . import viago_traffic_probes as probes
from . import viago_traffic_store as store

# 2026-01-01 = jeudi, 08:00 UTC
NOW = datetime(2026, 1, 1, 8, 0, tzinfo=timezone.utc).timestamp()


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "traffic.sqlite")

    def tearDown(self):
        self.dir.cleanup()

    def test_disabled_without_env_path(self):
        with mock.patch.dict(os.environ, {"VIAGO_TRAFFIC_DB": ""}):
            self.assertFalse(store.enabled())
            self.assertEqual(store.record({2: 20.0}), 0)
            self.assertEqual(store.lookup([2]), {})

    def test_record_and_lookup_typical_and_live(self):
        for _ in range(6):
            store.record({10: 12.0}, now=NOW, path=self.path)
        info = store.lookup([10, 11], now=NOW + 60, path=self.path)
        self.assertEqual(info[10]["typical"][0], 6)
        self.assertAlmostEqual(info[10]["typical"][1], 12.0)
        self.assertEqual(info[10]["live"][0], 6)
        self.assertNotIn(11, info)

    def test_live_expires_but_typical_stays(self):
        for _ in range(4):
            store.record({10: 15.0}, now=NOW, path=self.path)
        later = NOW + 3 * 3600
        store.record({99: 30.0}, now=later, path=self.path)       # purge du direct ancien
        info = store.lookup([10], now=later, path=self.path)
        self.assertNotIn("live", info.get(10, {}))
        # meme heure de la semaine une semaine plus tard : le typique est toujours la
        info_week = store.lookup([10], now=NOW + 7 * 86400, path=self.path)
        self.assertEqual(info_week[10]["typical"][0], 4)

    def test_invalid_speeds_ignored_and_no_identifier_columns(self):
        self.assertEqual(store.record({1: -5.0, 2: 500.0, 3: float("nan")}, now=NOW, path=self.path), 0)
        import sqlite3
        conn = sqlite3.connect(self.path)
        columns = {r[1] for t in ("typical", "live") for r in conn.execute(f"PRAGMA table_info({t})")}
        conn.close()
        self.assertEqual(columns, {"state", "how", "n", "mean", "bucket", "total"})

    def test_blend_needs_enough_samples(self):
        self.assertEqual(store.blended_seconds(100.0, 500.0, {"typical": (2, 5.0)}), (100.0, False))
        self.assertEqual(store.blended_seconds(100.0, 500.0, None), (100.0, False))

    def test_blend_moves_toward_observation_but_is_bounded(self):
        # prior 100 s ; observe 5 km/h sur 500 m = 360 s
        seconds, used = store.blended_seconds(100.0, 500.0, {"typical": (60, 5.0)})
        self.assertTrue(used)
        self.assertGreater(seconds, 100.0)
        self.assertLessEqual(seconds, 600.0)
        faster, _ = store.blended_seconds(100.0, 500.0, {"typical": (60, 120.0)})
        self.assertGreaterEqual(faster, 60.0)

    def test_live_adds_to_typical(self):
        base, _ = store.blended_seconds(100.0, 500.0, {"typical": (60, 30.0)})
        both, used = store.blended_seconds(100.0, 500.0, {"typical": (60, 30.0), "live": (10, 5.0)})
        self.assertTrue(used)
        self.assertGreater(both, base)


class ProbeValidationTests(unittest.TestCase):
    def test_clean_samples_filters_bad_input(self):
        good = {"lng": -13.7, "lat": 9.55, "kmh": 22, "hdg": 90}
        raw = [good, {**good, "kmh": 400}, {**good, "lng": 2.0}, {**good, "hdg": None}, "x", {**good, "kmh": True}]
        self.assertEqual(len(probes.clean_samples(raw)), 1)
        self.assertEqual(probes.clean_samples("nope"), [])
        self.assertEqual(len(probes.clean_samples([good] * 100)), probes.MAX_SAMPLES)

    def test_heading_picks_direction(self):
        row = (0, 7, 5.0, True, True, 90.0)           # arete orientee vers l'est
        self.assertEqual(probes.resolve_state(row, 80.0), 14)
        self.assertEqual(probes.resolve_state(row, 270.0), 15)
        self.assertIsNone(probes.resolve_state((0, 7, 60.0, True, True, 90.0), 90.0))   # trop loin
        self.assertIsNone(probes.resolve_state((0, 7, 5.0, True, False, 90.0), 270.0))  # sens interdit
        self.assertEqual(probes.resolve_state((0, 7, 5.0, True, False, 90.0), 100.0), 14)

    def test_one_value_per_state_per_request(self):
        agg = probes.aggregate([(4, 10.0), (4, 12.0), (4, 200.0), (6, 30.0)])
        self.assertEqual(agg[4], 12.0)
        self.assertEqual(agg[6], 30.0)

    def test_summary_uses_measures_when_covered(self):
        measured = vt.summarize("car", 1500.0, 1000.0, datetime(2026, 1, 1, 13, 0, tzinfo=timezone.utc), real=(4, 10))
        self.assertEqual(measured["source"], "measured")
        self.assertEqual(measured["level"], "tres_dense")
        prior = vt.summarize("car", 1500.0, 1000.0, datetime(2026, 1, 1, 13, 0, tzinfo=timezone.utc), real=(1, 10))
        self.assertEqual(prior["source"], "profile_estimate")


class TrafficMapTests(unittest.TestCase):
    def test_bbox_validation(self):
        from . import viago_traffic_map as tmap
        ok = {"w": "-13.75", "s": "9.50", "e": "-13.60", "n": "9.62"}
        self.assertEqual(tmap.parse_bbox(ok), (-13.75, 9.5, -13.6, 9.62))
        self.assertIsNone(tmap.parse_bbox({**ok, "e": "-12.0"}))          # trop large
        self.assertIsNone(tmap.parse_bbox({**ok, "w": "-13.5"}))          # inverse
        self.assertIsNone(tmap.parse_bbox({**ok, "s": "nan"}))
        self.assertIsNone(tmap.parse_bbox({}))
        self.assertIsNone(tmap.parse_bbox({"w": "10", "s": "10", "e": "10.1", "n": "10.1"}))   # hors Guinee

    def test_levels(self):
        from . import viago_traffic_map as tmap
        self.assertEqual(tmap.level_for_speed(35, 40), 0)
        self.assertEqual(tmap.level_for_speed(18, 40), 1)
        self.assertEqual(tmap.level_for_speed(6, 40), 2)
        self.assertEqual(tmap.level_for_speed(10, 0), 0)

    def test_live_preferred_over_typical(self):
        from . import viago_traffic_map as tmap
        self.assertEqual(tmap.observed_kmh({"typical": (10, 30.0), "live": (4, 8.0)}), 8.0)
        self.assertEqual(tmap.observed_kmh({"typical": (10, 30.0)}), 30.0)
        self.assertIsNone(tmap.observed_kmh({}))

    def test_snapshot_needs_enough_samples(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.sqlite")
            for _ in range(2):
                store.record({20: 10.0}, now=NOW, path=path)           # 2 < minimum : ignore
            for _ in range(6):
                store.record({22: 12.0}, now=NOW, path=path)
            snap = store.snapshot(now=NOW + 30, path=path)
            self.assertNotIn(20, snap)
            self.assertIn(22, snap)
            self.assertEqual(store.snapshot(now=NOW, path=os.path.join(d, "absent.sqlite")), {})


if __name__ == "__main__":
    unittest.main()


class ClientThrottleKeyTests(unittest.TestCase):
    """La cle de limitation vient de l'empreinte client, jamais d'une valeur arbitraire."""

    def _key(self, header):
        from rest_framework.test import APIRequestFactory
        from rest_framework.request import Request
        from .viago_throttle import ClientScopedRateThrottle

        extra = {"HTTP_X_VIAGO_CLIENT": header} if header is not None else {}
        request = Request(APIRequestFactory().post("/x/", {}, format="json", REMOTE_ADDR="127.0.0.1", **extra))
        throttle = ClientScopedRateThrottle()
        throttle.scope = "viago_traffic_probe"
        return throttle.get_cache_key(request, None)

    def test_distinct_clients_get_distinct_counters(self):
        self.assertNotEqual(self._key("a" * 24), self._key("b" * 24))

    def test_same_client_same_counter(self):
        self.assertEqual(self._key("0123456789abcdef01234567"), self._key("0123456789abcdef01234567"))

    def test_invalid_or_missing_header_falls_back_to_caller_address(self):
        fallback = self._key(None)
        self.assertIn("127.0.0.1", fallback)
        self.assertEqual(self._key("pas-une-empreinte"), fallback)
        self.assertEqual(self._key(""), fallback)
