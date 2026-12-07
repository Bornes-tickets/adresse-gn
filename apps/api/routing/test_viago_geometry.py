from __future__ import annotations

import unittest
from unittest.mock import patch

from unittest.mock import MagicMock

from routing import viago_geometry as vg
from routing.viago_geometry import ViagoGeometryUnavailable, make_viago_route


def snap(profile="motorcycle", edge=20, fraction=0.25):
    return {"status": "ok", "profile": profile, "edge_id": edge,
            "snapped_longitude": -13.58, "snapped_latitude": 9.64,
            "fraction": fraction}


class ViagoGeometryContractTests(unittest.TestCase):
    def test_no_route_never_draws_a_straight_line(self):
        selection = {"status": "no_route", "start_snap": snap(),
                     "end_snap": snap(edge=21), "selected_candidate": None}
        with patch("routing.viago_geometry.compose_gps_route", return_value=selection):
            result = make_viago_route(start_longitude=-13.58, start_latitude=9.64,
                                      end_longitude=-13.57, end_latitude=9.65,
                                      profile="motorcycle")
        self.assertIsNone(result["geometry"])
        self.assertEqual(result["status"], "no_route")

    def test_direct_segment_uses_selected_direction_and_profile(self):
        selection = {"status": "ok", "start_snap": snap(edge=20, fraction=0.2),
                     "end_snap": snap(edge=20, fraction=0.8),
                     "selected_candidate": {"kind": "same_edge_direct",
                                            "direction": "forward", "total_cost": 6}}
        with patch("routing.viago_geometry.compose_gps_route", return_value=selection), \
             patch("routing.viago_geometry._line_for_state",
                   return_value=([[-13.58, 9.64], [-13.57, 9.64]], 100)) as line:
            result = make_viago_route(start_longitude=-13.58, start_latitude=9.64,
                                      end_longitude=-13.57, end_latitude=9.64,
                                      profile="motorcycle")
        self.assertEqual(result["distance_m"], 100)
        line.assert_called_once()
        self.assertEqual(line.call_args.kwargs["profile"], "motorcycle")
        self.assertEqual(line.call_args.kwargs["state_id"], 40)

    def test_disconnected_network_is_rejected(self):
        selection = {"status": "ok", "start_snap": snap(edge=20, fraction=0.2),
                     "end_snap": snap(edge=21, fraction=0.8),
                     "selected_candidate": {"kind": "network", "start_state_id": 40,
                                            "end_state_id": 42, "total_cost": 8,
                                            "pg_cost": 6}}
        with patch("routing.viago_geometry.compose_gps_route", return_value=selection), \
             patch("routing.viago_geometry._network_states", return_value=[40, 42]), \
             patch("routing.viago_geometry._lines_for_portions",
                   return_value=[([[-13.58, 9.64], [-13.57, 9.64]], 100, 5.0),
                                 ([[-13.50, 9.64], [-13.49, 9.64]], 100, 5.0)]):
            with self.assertRaises(ViagoGeometryUnavailable):
                make_viago_route(start_longitude=-13.58, start_latitude=9.64,
                                 end_longitude=-13.49, end_latitude=9.64,
                                 profile="car")

    def test_all_three_profiles_accepted_without_network_access(self):
        for profile in ("car", "motorcycle", "foot"):
            selection = {"status": "tie_requires_policy", "start_snap": snap(profile),
                         "end_snap": snap(profile, edge=21), "selected_candidate": None}
            with self.subTest(profile=profile), \
                 patch("routing.viago_geometry.compose_gps_route", return_value=selection):
                result = make_viago_route(start_longitude=-13.58, start_latitude=9.64,
                                          end_longitude=-13.57, end_latitude=9.65,
                                          profile=profile)
                self.assertEqual(result["profile"], profile)
                self.assertIsNone(result["geometry"])


if __name__ == "__main__":
    unittest.main()


class ZoneRoutingTests(unittest.TestCase):
    def test_zone_sql_is_added_and_validated(self):
        from routing.state_od import StateODValidationError, render_edge_sql
        zone = (-13.74, 9.48, -13.57, 9.70)
        for kwargs in ({}, {"avoid_tracks": True}, {"avoid_edge_ids": [4, 9]}):
            sql = render_edge_sql("car", zone=zone, **kwargs)
            self.assertIn("ST_MakeEnvelope(-13.74, 9.48, -13.57, 9.7, 4326)", sql)
            self.assertEqual(sql.count("IN (SELECT e.edge_id * 2"), 2)
        self.assertNotIn("ST_MakeEnvelope", render_edge_sql("car"))
        for bad in ((1, 2, 3), (float("nan"), 0, 1, 1), (5, 0, 1, 1), "abc"):
            with self.assertRaises(StateODValidationError):
                render_edge_sql("car", zone=bad)

    def test_compute_zone_margin_and_long_trip_fallback(self):
        from routing.viago_geometry import compute_zone
        zone, inner = compute_zone(-13.6785, 9.5370, -13.6130, 9.6412)
        self.assertGreater(zone[2] - zone[0], 0.0655 + 0.1)
        self.assertGreater(inner[0], zone[0])
        self.assertIsNone(compute_zone(-13.68, 9.54, -10.0, 10.5))

    def test_falls_back_to_full_graph_when_path_touches_border(self):
        from routing import viago_geometry as vg
        calls = []

        def fake(**kwargs):
            calls.append(kwargs.get("zone"))
            return {"status": "ok", "geometry": {"coordinates": [[-13.60, 9.60], [-13.0, 9.0]]}}

        with patch.object(vg, "_make_viago_route_impl", side_effect=fake), \
             patch("django.db.transaction.atomic"):
            result = vg.make_viago_route(start_longitude=-13.60, start_latitude=9.60,
                                         end_longitude=-13.59, end_latitude=9.61,
                                         profile="car")
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(calls[0])
        self.assertIsNone(calls[1])
        self.assertNotIn("routing_scope", result)


class AlternativeEscalationTests(unittest.TestCase):
    def test_penalty_escalates_and_attempts_cover_it(self):
        import inspect
        from routing import viago_geometry as vg
        factors = vg.ALT_AVOID_FACTORS
        self.assertEqual(list(factors), sorted(factors))
        self.assertGreater(factors[-1], factors[0])
        self.assertGreaterEqual(vg.ALT_MAX_ATTEMPTS, 6)
        self.assertIn("avoid_factor", inspect.signature(vg._make_viago_route_impl).parameters)


class ViagoDurationEstimateTests(unittest.TestCase):
    """Garde-fou : le chemin de calcul de duree doit toujours s'executer sans exception
    (une fonction supprimee par erreur avait fait echouer tous les calculs d'itineraire)."""

    @staticmethod
    def db(length_m, speed, car_speed=None):
        db = MagicMock()
        db.cursor.return_value.__enter__.return_value.fetchone.return_value = (length_m, speed, car_speed)
        return db

    def seconds(self, profile, speed, length_m=1000.0, car_speed=None):
        return vg._seconds_for_state(state_id=0, profile=profile, start_fraction=0.0,
                                     end_fraction=1.0, db_connection=self.db(length_m, speed, car_speed))

    def test_all_profiles_return_a_finite_duration(self):
        for profile in ("car", "motorcycle", "foot"):
            for speed in (5.0, 25.0, 45.0, 60.0, 90.0):
                value = self.seconds(profile, speed, car_speed=speed)
                self.assertIsNotNone(value, (profile, speed))
                self.assertGreater(value, 0)

    def test_helpers_exist_and_are_sane(self):
        for name in ("_rush_factor", "_urban_factor", "_road_boost", "_effective_speed", "_in_conakry"):
            self.assertTrue(callable(getattr(vg, name, None)), name)
        self.assertEqual(vg._rush_factor("car", 30.0, now=__import__("datetime").datetime(2026, 1, 1, 8, 0)), 1.35)
        self.assertEqual(vg._rush_factor("car", 30.0, now=__import__("datetime").datetime(2026, 1, 1, 13, 0)), 1.0)
        self.assertEqual(vg._rush_factor("foot", 5.0, now=__import__("datetime").datetime(2026, 1, 1, 8, 0)), 1.0)

    def test_urban_trip_caps_speed_and_other_trips_are_boosted(self):
        token = vg._URBAN_TRIP.set(True)
        try:
            self.assertEqual(vg._road_boost(70.0), 40.0)
        finally:
            vg._URBAN_TRIP.reset(token)
        self.assertGreater(vg._road_boost(50.0), 50.0)
        self.assertEqual(vg._road_boost(20.0), 20.0)


from routing import viago_views as _vv
import unittest as _ut


class ViagoFastRerouteContractTests(_ut.TestCase):
    def _payload(self, **extra):
        return {"start_latitude": 9.6, "start_longitude": -13.6, "end_latitude": 9.5,
                "end_longitude": -13.7, "profile": "car", **extra}

    def test_fast_defaults_to_false_and_is_accepted(self):
        off = _vv.ViagoRequestSerializer(data=self._payload())
        self.assertTrue(off.is_valid(), off.errors)
        self.assertFalse(off.validated_data["fast"])
        on = _vv.ViagoRequestSerializer(data=self._payload(fast=True))
        self.assertTrue(on.is_valid(), on.errors)
        self.assertTrue(on.validated_data["fast"])

    def test_fast_never_reaches_route_computation_and_uses_light_search(self):
        from routing import viago_staging_views
        import inspect
        source = inspect.getsource(viago_staging_views)
        self.assertIn('params.pop("fast", None)', source)
        self.assertEqual(viago_staging_views.FAST_CANDIDATE_LIMIT, 16)
        self.assertIn("5000 if fast else 12000", source)
