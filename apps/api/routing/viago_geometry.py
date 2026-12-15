"""Read-only, fail-closed geometry reconstruction for Viago routing.

Uses the GPS composition contract as the source of truth. Never draws an
approximate straight line. This implementation is intended for controlled
local graph validation before enabling a public endpoint.
"""
from __future__ import annotations

import contextvars
import json
import math
from collections.abc import Mapping

from django.db import connection

from .gps_route import compose_gps_route
from .snap import snap_point_to_routing_graph
from .viago_maneuvers import graph_maneuvers
from .state_od import execute_state_od_matrix, render_edge_sql


class ViagoGeometryUnavailable(RuntimeError):
    """No verified road geometry can be returned."""


PATH_SQL = """
SELECT path_seq, node, edge, agg_cost
FROM pgr_dijkstra(%s::text, %s::bigint, %s::bigint, directed := true)
ORDER BY path_seq
""".strip()

EDGE_SQL = """
SELECT
  ST_AsGeoJSON(
    CASE WHEN %s
      THEN ST_Reverse(ST_LineSubstring(e.geom, %s, %s))
      ELSE ST_LineSubstring(e.geom, %s, %s)
    END
  ) AS line_geojson,
  ST_Length(ST_LineSubstring(e.geom, %s, %s)::geography) AS length_m
FROM maps_routing_stage.routing_edges AS e
JOIN {profile_view} AS pv ON pv.id = e.edge_id
WHERE e.edge_id = %s
  AND ST_GeometryType(e.geom) = 'ST_LineString'
  AND (CASE WHEN %s THEN pv.reverse_cost ELSE pv.cost END) >= 0
""".strip()

PROFILE_VIEW = {
    "car": "maps_routing_stage.routing_edges_car",
    "motorcycle": "maps_routing_stage.routing_edges_motorcycle",
    "foot": "maps_routing_stage.routing_edges_foot",
}

# Estimation de duree distincte des couts ponderes pgRouting.
PROFILE_SPEED_COLUMN = {
    "car": "car_effective_speed_kmh",
    "motorcycle": "motorcycle_effective_speed_kmh",
    "foot": "foot_effective_speed_kmh",
}

DURATION_SQL = """
SELECT
  ST_Length(ST_LineSubstring(e.geom, %s, %s)::geography),
  w.{speed_column},
  w.car_effective_speed_kmh
FROM maps_routing_stage.routing_edges AS e
JOIN maps_routing_stage.routing_ways AS w ON w.way_id = e.way_id
JOIN {profile_view} AS pv ON pv.id = e.edge_id
WHERE e.edge_id = %s
  AND ST_GeometryType(e.geom) = 'ST_LineString'
  AND (CASE WHEN %s THEN pv.reverse_cost ELSE pv.cost END) >= 0
""".strip()


# Estimation de duree en ville (ESTIMATION, pas une mesure) : les vitesses de calcul correspondent a une route
# sans aucun ralentissement. Sur les routes lentes (rues urbaines), la duree affichee est majoree.
# Ne change JAMAIS le choix de l'itineraire (les couts de routage restent inchanges). VIAGO_URBAN_SLOWDOWN=0 coupe.
URBAN_SPEED_MAX_KMH = 50.0
# Reglable sans modifier le code : VIAGO_URBAN_FACTOR_CAR / VIAGO_URBAN_FACTOR_MOTORCYCLE (ex. 1.15). Les vitesses de base
# sont deja prudentes (voir infra/ops/inspect-speeds.py) : la majoration urbaine ne doit pas s'y ajouter trop fortement.
def _env_factor(name: str, default: float) -> float:
    import os
    try:
        value = float(os.environ.get(name, default))
        return value if 1.0 <= value <= 3.0 else default
    except (TypeError, ValueError):
        return default


URBAN_SLOWDOWN = {"car": _env_factor("VIAGO_URBAN_FACTOR_CAR", 1.15),
                  "motorcycle": _env_factor("VIAGO_URBAN_FACTOR_MOTORCYCLE", 1.1)}


# Les vitesses de base du graphe sont tres prudentes sur les routes correctes hors ville (nationales, primaires,
# secondaires) : majoration >= 30 km/h, plafonnee. En revanche, DANS Conakry (depart ET arrivee dans l'agglomeration),
# la circulation dense limite la vitesse moyenne : pas de majoration, vitesse plafonnee. ESTIMATIONS seulement.
# Reglages : VIAGO_ROAD_SPEED_BOOST (1.0 = aucune), VIAGO_ROAD_SPEED_CAP (km/h), VIAGO_URBAN_TRIP_CAP (km/h).
_URBAN_TRIP = contextvars.ContextVar("viago_urban_trip", default=False)
CONAKRY_BBOX = (-13.85, 9.40, -13.50, 9.80)  # lng_min, lat_min, lng_max, lat_max


def _in_conakry(lng, lat) -> bool:
    try:
        return (CONAKRY_BBOX[0] <= float(lng) <= CONAKRY_BBOX[2]) and (CONAKRY_BBOX[1] <= float(lat) <= CONAKRY_BBOX[3])
    except (TypeError, ValueError):
        return False


def _env_float(name: str, default: float, low: float, high: float) -> float:
    import os
    try:
        value = float(os.environ.get(name, default))
        return value if low <= value <= high else default
    except (TypeError, ValueError):
        return default


def _road_boost(speed_kmh):
    if speed_kmh is None or not math.isfinite(speed_kmh):
        return speed_kmh
    if _URBAN_TRIP.get():
        return min(speed_kmh, _env_float("VIAGO_URBAN_TRIP_CAP", 40.0, 15.0, 90.0))
    if speed_kmh < 30.0:
        return speed_kmh
    boost = _env_float("VIAGO_ROAD_SPEED_BOOST", 1.2, 1.0, 2.0)
    cap = _env_float("VIAGO_ROAD_SPEED_CAP", 80.0, 30.0, 130.0)
    return min(speed_kmh * boost, max(cap, speed_kmh))


def _effective_speed(profile, speed_kmh, car_speed_kmh):
    """Une moto n'est jamais supposee plus lente qu'une voiture sur la meme route (hypothese d'estimation)."""
    if profile == "motorcycle" and car_speed_kmh is not None and math.isfinite(car_speed_kmh) and car_speed_kmh > 0:
        speed = max(speed_kmh, car_speed_kmh) if speed_kmh is not None else car_speed_kmh
    else:
        speed = speed_kmh
    return _road_boost(speed) if profile in ("car", "motorcycle") else speed


# Heures de pointe (UTC = heure de Conakry) : duree majoree, ESTIMATION par profil horaire (voir viago_traffic.py).
# VIAGO_RUSH_HOUR=0 ou VIAGO_TRAFFIC=0 coupe ; VIAGO_TRAFFIC_INTENSITY regle l'amplitude.
RUSH_FACTOR = {"car": 1.35, "motorcycle": 1.15}
# Somme des durees « sans trafic » de la route calculee (pour afficher le retard estime).
_FREE_FLOW_ACC = contextvars.ContextVar("viago_free_flow_s", default=0.0)
# (troncons ajustes par des mesures reelles, troncons au total) pour la route en cours de calcul.
_TRAFFIC_REAL = contextvars.ContextVar("viago_traffic_real", default=(0, 0))


def _rush_factor(profile, speed_kmh, now=None) -> float:
    from .viago_traffic import traffic_factor
    return traffic_factor(profile, speed_kmh, now)


def _urban_factor(profile, speed_kmh) -> float:
    import os
    if os.environ.get("VIAGO_URBAN_SLOWDOWN", "1").strip() in ("0", "false", "off"):
        return 1.0
    if speed_kmh is None or not math.isfinite(speed_kmh) or speed_kmh > URBAN_SPEED_MAX_KMH:
        return 1.0
    return URBAN_SLOWDOWN.get(profile, 1.0)



def _seconds_for_state(*, state_id: int, profile: str,
                       start_fraction: float, end_fraction: float,
                       db_connection=connection) -> float | None:
    """Duree estimee sur la portion reelle du segment selectionne."""
    speed_column = PROFILE_SPEED_COLUMN.get(profile)
    if speed_column is None:
        return None

    if not all(math.isfinite(v) for v in (start_fraction, end_fraction)):
        return None

    if not (0 <= start_fraction <= 1 and 0 <= end_fraction <= 1):
        return None

    reverse = bool(state_id % 2)

    if start_fraction != end_fraction and reverse != (start_fraction > end_fraction):
        return None

    low, high = sorted((start_fraction, end_fraction))

    query = DURATION_SQL.format(
        speed_column=speed_column,
        profile_view=PROFILE_VIEW[profile],
    )

    with db_connection.cursor() as cursor:
        cursor.execute(
            query,
            [low, high, state_id // 2, reverse],
        )
        row = cursor.fetchone()

    if row is None or row[0] is None or row[1] is None:
        return None

    try:
        length_m = float(row[0])
        speed_kmh = float(row[1])
        car_kmh = None if row[2] is None else float(row[2])
        speed_kmh = _effective_speed(profile, speed_kmh, car_kmh)
    except (TypeError, ValueError, OverflowError):
        return None

    if not (math.isfinite(length_m) and math.isfinite(speed_kmh)):
        return None

    if length_m < 0 or speed_kmh <= 0:
        return None

    free_flow = length_m * 3.6 / speed_kmh * _urban_factor(profile, speed_kmh)
    seconds = free_flow * _rush_factor(profile, speed_kmh)
    if math.isfinite(free_flow):
        _FREE_FLOW_ACC.set(_FREE_FLOW_ACC.get() + free_flow)

    return seconds if math.isfinite(seconds) and seconds >= 0 else None


BATCH_SQL = """
WITH req AS (
  SELECT t.edge_id, t.lo, t.hi, t.rev, t.ord
  FROM unnest(%s::bigint[], %s::float8[], %s::float8[], %s::boolean[])
       WITH ORDINALITY AS t(edge_id, lo, hi, rev, ord)
)
SELECT
  req.ord,
  ST_AsGeoJSON(
    CASE WHEN req.rev
      THEN ST_Reverse(ST_LineSubstring(e.geom, req.lo, req.hi))
      ELSE ST_LineSubstring(e.geom, req.lo, req.hi)
    END
  ) AS line_geojson,
  ST_Length(ST_LineSubstring(e.geom, req.lo, req.hi)::geography) AS length_m,
  w.{speed_column} AS speed_kmh,
  w.car_effective_speed_kmh AS car_speed_kmh
FROM req
JOIN maps_routing_stage.routing_edges AS e ON e.edge_id = req.edge_id
JOIN {profile_view} AS pv ON pv.id = e.edge_id
LEFT JOIN maps_routing_stage.routing_ways AS w ON w.way_id = e.way_id
WHERE ST_GeometryType(e.geom) = 'ST_LineString'
  AND (CASE WHEN req.rev THEN pv.reverse_cost ELSE pv.cost END) >= 0
ORDER BY req.ord
""".strip()


def _lines_for_portions(*, portions, profile: str,
                        db_connection=connection):
    """One SQL round trip for all path edges.

    Same checks as _line_for_state / _seconds_for_state. Returns a list of
    (coordinates, length_m, seconds_or_None) in path order.
    """
    if profile not in PROFILE_VIEW:
        raise ViagoGeometryUnavailable("Unknown routing profile.")
    edge_ids, lows, highs, revs = [], [], [], []
    for state_id, begin, finish in portions:
        if not 0 <= begin <= 1 or not 0 <= finish <= 1:
            raise ViagoGeometryUnavailable("Invalid edge fractions.")
        reverse = bool(state_id % 2)
        if reverse != (begin > finish) and begin != finish:
            raise ViagoGeometryUnavailable("Direction disagrees with state.")
        low, high = sorted((begin, finish))
        edge_ids.append(state_id // 2)
        lows.append(low)
        highs.append(high)
        revs.append(reverse)
    query = BATCH_SQL.format(
        speed_column=PROFILE_SPEED_COLUMN[profile],
        profile_view=PROFILE_VIEW[profile],
    )
    with db_connection.cursor() as cursor:
        cursor.execute(query, [edge_ids, lows, highs, revs])
        rows = cursor.fetchall()
    by_ord = {int(r[0]): r for r in rows}
    out = []
    free_total = 0.0
    for index in range(1, len(portions) + 1):
        row = by_ord.get(index)
        if row is None:
            raise ViagoGeometryUnavailable(
                "No profile-compatible geometry for state.")
        try:
            geometry = json.loads(row[1])
            points = geometry["coordinates"]
            distance = float(row[2])
            if geometry["type"] != "LineString" or len(points) < 2:
                raise ValueError("Not a LineString")
            if not math.isfinite(distance) or distance < 0:
                raise ValueError("Invalid length")
            for point in points:
                if len(point) < 2 or not all(
                        math.isfinite(float(v)) for v in point[:2]):
                    raise ValueError("Invalid coordinate")
            line = [[float(v) for v in p[:2]] for p in points]
        except (TypeError, ValueError, KeyError, IndexError,
                json.JSONDecodeError) as exc:
            raise ViagoGeometryUnavailable("Invalid PostGIS geometry.") from exc
        seconds = None
        try:
            speed = None if row[3] is None else float(row[3])
            car_kmh = None if row[4] is None else float(row[4])
            speed = _effective_speed(profile, speed, car_kmh)
            if speed is not None and speed > 0 and math.isfinite(speed):
                free_flow = distance * 3.6 / speed * _urban_factor(profile, speed)
                value = free_flow * _rush_factor(profile, speed)
                seconds = value if math.isfinite(value) and value >= 0 else None
                if seconds is not None:
                    free_total += free_flow
        except (TypeError, ValueError, OverflowError):
            seconds = None
        out.append((line, distance, seconds))
    _FREE_FLOW_ACC.set(free_total)
    # Phase 2 : mesures reelles anonymes (si le stockage est actif) fondues avec l'estimation par profil.
    try:
        from . import viago_traffic_store as _ts
        if profile in ("car", "motorcycle") and _ts.enabled():
            info = _ts.lookup([p[0] for p in portions])
            used_edges = 0
            for idx, (line, distance, seconds) in enumerate(out):
                if seconds is None or not info:
                    continue
                blended, used = _ts.blended_seconds(seconds, distance, info.get(int(portions[idx][0])))
                if used:
                    out[idx] = (line, distance, blended)
                    used_edges += 1
            _TRAFFIC_REAL.set((used_edges, len(out)))
    except Exception as exc:  # facultatif : l'estimation par profil reste valable
        print("VIAGO_TRAFFIC_STORE_EXCEPTION =", type(exc).__name__, str(exc)[:200], flush=True)
    return out


def _line_for_state(*, state_id: int, profile: str,
                    start_fraction: float, end_fraction: float,
                    db_connection=connection) -> tuple[list[list[float]], float]:
    """Read the exact directed substring of a road edge from PostGIS."""
    if profile not in PROFILE_VIEW:
        raise ViagoGeometryUnavailable("Unknown routing profile.")
    if not 0 <= start_fraction <= 1 or not 0 <= end_fraction <= 1:
        raise ViagoGeometryUnavailable("Invalid edge fractions.")
    reverse = bool(state_id % 2)
    if reverse != (start_fraction > end_fraction):
        # Zero-length paths can be unambiguously oriented either way.
        if start_fraction != end_fraction:
            raise ViagoGeometryUnavailable("Direction disagrees with state.")
    low, high = sorted((start_fraction, end_fraction))
    query = EDGE_SQL.format(profile_view=PROFILE_VIEW[profile])
    with db_connection.cursor() as cursor:
        cursor.execute(query, [reverse, low, high, low, high,
                               low, high, state_id // 2, reverse])
        row = cursor.fetchone()
    if row is None:
        raise ViagoGeometryUnavailable("No profile-compatible geometry for state.")
    try:
        geometry = json.loads(row[0])
        points = geometry["coordinates"]
        distance = float(row[1])
        if geometry["type"] != "LineString" or len(points) < 2:
            raise ValueError("Not a LineString")
        if not math.isfinite(distance) or distance < 0:
            raise ValueError("Invalid length")
        for point in points:
            if len(point) < 2 or not all(math.isfinite(float(v)) for v in point[:2]):
                raise ValueError("Invalid coordinate")
        return [[float(v) for v in p[:2]] for p in points], distance
    except (TypeError, ValueError, KeyError, IndexError, json.JSONDecodeError) as exc:
        raise ViagoGeometryUnavailable("Invalid PostGIS geometry.") from exc


def _haversine_m(a: list[float], b: list[float]) -> float:
    radius = 6371008.8
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, math.radians(b[0] - a[0])
    h = math.sin(dlat / 2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon / 2)**2
    return 2 * radius * math.asin(min(1, math.sqrt(h)))


def _network_states(*, candidate: Mapping, profile: str,
                    db_connection=connection, path_sink=None) -> list[int]:
    start_id = int(candidate["start_state_id"])
    end_id = int(candidate["end_state_id"])
    rows = (path_sink or {}).get((start_id, end_id))
    if rows is None:
        with db_connection.cursor() as cursor:
            cursor.execute(PATH_SQL, [render_edge_sql(profile), start_id, end_id])
            rows = cursor.fetchall()
    if not rows:
        raise ViagoGeometryUnavailable("No network path.")
    nodes = []
    for i, row in enumerate(rows):
        if int(row[0]) != i + 1:
            raise ViagoGeometryUnavailable("Discontinuous path sequence.")
        nodes.append(int(row[1]))
    if nodes[0] != start_id or nodes[-1] != end_id:
        raise ViagoGeometryUnavailable("Path does not match selected states.")
    if int(rows[-1][2]) != -1:
        raise ViagoGeometryUnavailable("Path terminal edge is missing.")
    pg_cost = float(rows[-1][3])
    if not math.isclose(pg_cost, float(candidate["pg_cost"]), rel_tol=1e-7, abs_tol=1e-6):
        raise ViagoGeometryUnavailable("Selected path cost changed.")
    if len(nodes) > 20000:
        raise ViagoGeometryUnavailable("Path exceeds geometry safety limit.")
    return nodes


# Beyond this, a point is not on/near any road usable by the profile.
DEFAULT_MAX_SNAP_DISTANCE_M = 1000.0


_ROUTE_CACHE: dict = {}
_ROUTE_CACHE_TTL_S = 600
_ROUTE_CACHE_MAX = 32


def _route_key(profile, start_longitude, start_latitude, end_longitude, end_latitude):
    return (str(profile), round(float(start_longitude), 6), round(float(start_latitude), 6),
            round(float(end_longitude), 6), round(float(end_latitude), 6))


def _cache_get(key):
    import time
    entry = _ROUTE_CACHE.get(key)
    if entry and time.monotonic() - entry["t"] <= _ROUTE_CACHE_TTL_S:
        return entry
    _ROUTE_CACHE.pop(key, None)
    return None


def _cache_put(key, edges, route_result):
    import time
    if len(_ROUTE_CACHE) >= _ROUTE_CACHE_MAX:
        oldest = min(_ROUTE_CACHE, key=lambda k: _ROUTE_CACHE[k]["t"])
        _ROUTE_CACHE.pop(oldest, None)
    _ROUTE_CACHE[key] = {
        "t": time.monotonic(), "main_edges": list(edges),
        "main_ids": {e for e, _ in edges},
        "main_distance": route_result.get("distance_m"),
        "main_duration": route_result.get("duration_s"),
        "alts": [], "rejected": set(), "attempts": 0,
    }


ZONE_MIN_MARGIN_DEG = 0.05
ZONE_MARGIN_FACTOR = 0.5
ZONE_MAX_STRAIGHT_M = 60000.0


def zone_routing_enabled() -> bool:
    import os
    return os.environ.get("VIAGO_ZONE_ROUTING", "1").strip() not in ("0", "false", "off")


def compute_zone(start_longitude, start_latitude, end_longitude, end_latitude):
    """Return (zone, inner) or None. zone = bbox of start/end expanded by
    max(0.05 deg, 0.5 x largest span); inner = zone shrunk by a border band.
    None when the trip is too long: the full graph is then used."""
    try:
        lons = (float(start_longitude), float(end_longitude))
        lats = (float(start_latitude), float(end_latitude))
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in lons + lats):
        return None
    straight = _haversine_m([lons[0], lats[0]], [lons[1], lats[1]])
    if straight > ZONE_MAX_STRAIGHT_M:
        return None
    span = max(max(lons) - min(lons), max(lats) - min(lats))
    margin = max(ZONE_MIN_MARGIN_DEG, ZONE_MARGIN_FACTOR * span)
    zone = (min(lons) - margin, min(lats) - margin, max(lons) + margin, max(lats) + margin)
    band = max(0.01, 0.25 * margin)
    inner = (zone[0] + band, zone[1] + band, zone[2] - band, zone[3] - band)
    return zone, inner


def _touches_border(geometry, inner) -> bool:
    if not geometry:
        return True
    for point in geometry.get("coordinates", ()):
        if not (inner[0] <= point[0] <= inner[2] and inner[1] <= point[1] <= inner[3]):
            return True
    return False


def make_viago_route(**kwargs) -> dict:
    """Point d'entree : signale si le trajet est urbain (Conakry) pour l'estimation des durees."""
    urban = _in_conakry(kwargs.get("start_longitude"), kwargs.get("start_latitude")) and \
        _in_conakry(kwargs.get("end_longitude"), kwargs.get("end_latitude"))
    token = _URBAN_TRIP.set(urban)
    try:
        return _make_viago_route_zoned(**kwargs)
    finally:
        _URBAN_TRIP.reset(token)


def _make_viago_route_zoned(**kwargs) -> dict:
    """Route restreinte a une zone autour du trajet (rapide), avec repli sur
    le graphe complet si : trajet trop long, aucun chemin, chemin touchant le
    bord de la zone, ou erreur. Le repli garantit le comportement d'origine."""
    zone_info = None
    if zone_routing_enabled() and "zone" not in kwargs:
        zone_info = compute_zone(kwargs.get("start_longitude"), kwargs.get("start_latitude"),
                                 kwargs.get("end_longitude"), kwargs.get("end_latitude"))
    if zone_info is None:
        return _make_viago_route_impl(**kwargs)
    zone, inner = zone_info
    alias = getattr(kwargs.get("db_connection", connection), "alias", None)
    from django.db import transaction
    try:
        with transaction.atomic(using=alias):
            result = _make_viago_route_impl(**kwargs, zone=zone)
        if (result.get("status") == "ok" and result.get("geometry")
                and not _touches_border(result["geometry"], inner)):
            result["routing_scope"] = "zone"
            return result
    except Exception as exc:
        print("VIAGO_ZONE_FALLBACK =", type(exc).__name__, str(exc)[:200], flush=True)
    if kwargs.get("edge_ids_sink") is not None:
        kwargs["edge_ids_sink"].clear()
    _ROUTE_CACHE.pop(_route_key(kwargs["profile"], kwargs["start_longitude"],
                                kwargs["start_latitude"], kwargs["end_longitude"],
                                kwargs["end_latitude"]), None)
    return _make_viago_route_impl(**kwargs)


def _make_viago_route_impl(*, start_longitude: float, start_latitude: float,
                     end_longitude: float, end_latitude: float,
                     profile: str, candidate_limit: int = 64,
                     db_connection=connection,
                     max_snap_distance_m: float = DEFAULT_MAX_SNAP_DISTANCE_M,
                     avoid_edge_ids=None, edge_ids_sink: list | None = None,
                     include_surface: bool = False, zone=None,
                     avoid_factor: float = 3.0) -> dict:
    """Compose GPS path and derive verified GeoJSON for its selected candidate.

    The existing compose_gps_route arbitration is never bypassed.
    When it cannot select one candidate, no map geometry is emitted.
    """
    if profile not in PROFILE_VIEW:
        raise ValueError("profile must be car, motorcycle, or foot")
    path_sink: dict = {}
    selection = compose_gps_route(
        start_longitude=start_longitude, start_latitude=start_latitude,
        end_longitude=end_longitude, end_latitude=end_latitude,
        profile=profile, candidate_limit=candidate_limit,
        state_od_executor=lambda **kwargs: execute_state_od_matrix(
            **kwargs, connection_obj=db_connection,
            path_sink=path_sink, avoid_edge_ids=avoid_edge_ids,
            avoid_tracks=(str(profile).lower() == "car"), zone=zone,
            avoid_factor=avoid_factor),
        snapper=lambda **kwargs: snap_point_to_routing_graph(
            **kwargs, connection_obj=db_connection,
            max_distance_m=max_snap_distance_m),
    )
    status = selection["status"]
    result = {"status": status, "profile": profile,
              "geometry": None, "distance_m": None,
              "total_cost": None, "cost_unit": "graph_weight", "maneuvers": []}
    if status != "ok":
        return result

    selected = selection["selected_candidate"]
    start = selection["start_snap"]
    end = selection["end_snap"]
    if not selected:
        raise ViagoGeometryUnavailable("No unique selected route.")
    kind = selected["kind"]
    _FREE_FLOW_ACC.set(0.0)
    _TRAFFIC_REAL.set((0, 0))
    segments: list[tuple[list[list[float]], float]] = []
    duration_portions: list[tuple[int, float, float]] = []
    batch_seconds = None
    if kind == "same_edge_zero":
        p = [float(start["snapped_longitude"]), float(start["snapped_latitude"])]
        return {**result, "geometry": {"type": "LineString", "coordinates": [p, p]},
                "distance_m": 0.0, "total_cost": 0.0,
                "duration_s": 0.0,
                "duration_source": "profile_effective_speed", "maneuvers": []}
    if kind == "same_edge_direct":
        state = int(start["edge_id"]) * 2 + (selected["direction"] == "reverse")
        segments.append(_line_for_state(
            state_id=state, profile=profile,
            start_fraction=float(start["fraction"]), end_fraction=float(end["fraction"]),
            db_connection=db_connection))
        duration_portions.append((
            state, float(start["fraction"]), float(end["fraction"])
        ))
    elif kind == "network":
        nodes = _network_states(candidate=selected, profile=profile,
                                db_connection=db_connection,
                                path_sink=path_sink)
        for i, state in enumerate(nodes):
            reverse = bool(state % 2)
            first = i == 0
            last = i == len(nodes) - 1
            begin = float(start["fraction"]) if first else (1.0 if reverse else 0.0)
            finish = float(end["fraction"]) if last else (0.0 if reverse else 1.0)
            duration_portions.append((state, begin, finish))
        batch_rows = _lines_for_portions(
            portions=duration_portions, profile=profile,
            db_connection=db_connection)
        segments.extend((line, length) for line, length, _ in batch_rows)
        batch_seconds = [seconds for _, _, seconds in batch_rows]
    else:
        raise ViagoGeometryUnavailable("Unrecognized selected candidate.")

    coordinates: list[list[float]] = []
    distance_m = 0.0
    for line, length in segments:
        if coordinates and _haversine_m(coordinates[-1], line[0]) > 3.0:
            raise ViagoGeometryUnavailable("Road geometry is not continuous.")
        coordinates.extend(line if not coordinates else line[1:])
        distance_m += length
    if len(coordinates) < 2:
        raise ViagoGeometryUnavailable("Path has insufficient coordinates.")
    path_edges = [(state_id // 2, float(length))
                  for (state_id, _, _), (_, length) in zip(duration_portions, segments)]
    if edge_ids_sink is not None:
        edge_ids_sink.extend(path_edges)
    route_result = {
        **result,
        "geometry": {
            "type": "LineString",
            "coordinates": coordinates,
        },
        "distance_m": round(distance_m, 2),
        "total_cost": float(selected["total_cost"]),
    }

    # Diagnostic : ecart entre le point GPS demande et son projete sur le graphe.
    # Un ecart eleve = le graphe n'a pas la route sur laquelle roule l'utilisateur.
    try:
        route_result["start_snap_distance_m"] = round(float(start["distance_m"]), 1)
    except (KeyError, TypeError, ValueError):
        pass

    # Guidance is optional: topology or routing metadata failures must never
    # invalidate a verified path. No guessed turns from bends in a polyline.
    try:
        route_result["maneuvers"] = graph_maneuvers(
            portions=duration_portions, segments=segments,
            total_m=distance_m, db_connection=db_connection)
    except Exception as exc:
        print(
            "VIAGO_GUIDANCE_EXCEPTION =",
            type(exc).__name__,
            str(exc)[:500],
            flush=True,
        )
        route_result["maneuvers"] = []

    # Le calcul du temps ne doit pas invalider une route deja verifiee.
    if batch_seconds is not None:
        portions = batch_seconds
    else:
        try:
            portions = [
                _seconds_for_state(
                    state_id=state_id,
                    profile=profile,
                    start_fraction=begin,
                    end_fraction=finish,
                    db_connection=db_connection,
                )
                for state_id, begin, finish in duration_portions
            ]
        except Exception:
            portions = [None]

    if portions and all(value is not None for value in portions):
        total_seconds = sum(portions)

        if math.isfinite(total_seconds) and total_seconds >= 0:
            route_result["duration_s"] = round(total_seconds, 1)
            route_result["duration_source"] = "profile_effective_speed"
            try:
                from .viago_traffic import summarize
                traffic = summarize(profile, total_seconds, _FREE_FLOW_ACC.get(), real=_TRAFFIC_REAL.get())
                if traffic:
                    route_result["traffic"] = traffic
            except Exception as exc:  # information facultative : jamais bloquante
                print("VIAGO_TRAFFIC_EXCEPTION =", type(exc).__name__, str(exc)[:200], flush=True)

    # Revetement : information facultative (desactivee par defaut cote interface).
    try:
        if not include_surface:
            raise LookupError("surface disabled")
        from .viago_surface import surface_summary
        route_result["surface"] = surface_summary(
            portions=duration_portions,
            lengths=[length for _, length in segments],
            db_connection=db_connection)
    except LookupError:
        pass
    except Exception as exc:
        print("VIAGO_SURFACE_EXCEPTION =", type(exc).__name__,
              str(exc)[:300], flush=True)
        route_result["surface"] = None

    if avoid_edge_ids is None:
        _cache_put(_route_key(profile, start_longitude, start_latitude,
                              end_longitude, end_latitude), path_edges, route_result)
    return route_result


ALT_PENALTY_OVERLAP_MAX = 0.85   # part de longueur commune maximale avec un itineraire deja retenu
ALT_MAX_DISTANCE_RATIO = 1.7
ALT_MAX_DURATION_RATIO = 2.4
# Penalite croissante a chaque tentative : plus on insiste, plus l'alternative doit s'ecarter des routes deja prises.
ALT_AVOID_FACTORS = (3.0, 5.0, 8.0, 12.0, 16.0, 20.0)
ALT_MAX_ATTEMPTS = 6


def _shared_ratio(edges_a: list, edges_b_ids: set) -> float:
    total = sum(length for _, length in edges_a) or 1.0
    return sum(length for edge, length in edges_a if edge in edges_b_ids) / total


def make_viago_alternatives(*, count: int = 2, db_connection=connection, **kwargs) -> dict:
    """Itineraire principal + jusqu'a `count` alternatives (methode de la penalite).

    Chaque alternative est un VRAI chemin du graphe (memes controles que le
    principal) calcule en majorant le cout des arcs deja empruntes. Rien
    n'est invente : une alternative trop longue ou trop proche est ecartee.
    Le principal et les alternatives deja calcules sont gardes 10 min en memoire :
    une demande suivante ne recalcule que ce qui manque."""
    from django.db import transaction

    key = _route_key(kwargs["profile"], kwargs["start_longitude"], kwargs["start_latitude"],
                     kwargs["end_longitude"], kwargs["end_latitude"])
    entry = _cache_get(key)
    if entry is None:
        main = make_viago_route(**kwargs, db_connection=db_connection)
        entry = _cache_get(key)
        if main.get("status") != "ok" or not main.get("geometry") or entry is None:
            main["alternatives"] = []
            return main
    else:
        main = {"status": "ok", "profile": kwargs["profile"], "main_cached": True}
    alias = getattr(db_connection, "alias", None)
    count = max(0, min(int(count), 2))
    while len(entry["alts"]) < count and entry["attempts"] < ALT_MAX_ATTEMPTS:
        entry["attempts"] += 1
        avoid = set(entry["main_ids"]) | entry["rejected"]
        for ids, _ in entry["alts"]:
            avoid |= ids
        sink: list = []
        try:
            with transaction.atomic(using=alias):   # savepoint : un echec n'annule rien d'autre
                alt = make_viago_route(**kwargs, db_connection=db_connection,
                                       avoid_edge_ids=sorted(avoid), edge_ids_sink=sink,
                                       avoid_factor=ALT_AVOID_FACTORS[max(0, min(entry["attempts"] - 1 - len(entry["alts"]), len(ALT_AVOID_FACTORS) - 1))])
        except Exception as exc:
            print("VIAGO_ALT_EXCEPTION try", entry["attempts"], "=", type(exc).__name__, str(exc)[:300], flush=True)
            entry["attempts"] = 99
            break
        if alt.get("status") != "ok" or not alt.get("geometry") or not sink:
            entry["attempts"] = 99
            break
        ids = {e for e, _ in sink}
        others = [entry["main_ids"]] + [i for i, _ in entry["alts"]]
        too_close = any(_shared_ratio(sink, other) > ALT_PENALTY_OVERLAP_MAX for other in others)
        too_long = (alt.get("distance_m") or 0) > ALT_MAX_DISTANCE_RATIO * (entry["main_distance"] or 1)
        too_slow = bool(entry["main_duration"] and alt.get("duration_s")
                        and alt["duration_s"] > ALT_MAX_DURATION_RATIO * entry["main_duration"])
        print("VIAGO_ALT_TRY", entry["attempts"], "close=%s long=%s slow=%s" % (too_close, too_long, too_slow),
              "dist=%s main=%s dur=%s mainDur=%s" % (alt.get("distance_m"), entry["main_distance"], alt.get("duration_s"), entry["main_duration"]),
              "overlap=%s" % [round(_shared_ratio(sink, o), 2) for o in others], flush=True)
        if too_close or too_long or too_slow:
            entry["rejected"] |= ids
            continue
        entry["alts"].append((ids, alt))
    main["alternatives"] = [r for _, r in entry["alts"][:count]]
    return main
