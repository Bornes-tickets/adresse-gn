"""Carte du trafic Viago : tronçons dont la vitesse est MESUREE (phase 3). Rien n'est colore sans mesures."""
from __future__ import annotations

import json
import math
import secrets
import time

from django.conf import settings
from django.db import connections, transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import viago_traffic_store as store
from .viago_throttle import ClientScopedRateThrottle

MAX_SPAN_DEG = 0.5
MAX_FEATURES = 1500
CACHE_TTL_S = 30
_CACHE: dict = {}

EDGE_SQL = """
SELECT e.edge_id, ST_AsGeoJSON(e.geom), w.car_effective_speed_kmh
FROM maps_routing_stage.routing_edges AS e
LEFT JOIN maps_routing_stage.routing_ways AS w ON w.way_id = e.way_id
WHERE e.edge_id = ANY(%s::bigint[])
  AND e.geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)
LIMIT %s
""".strip()


def parse_bbox(params):
    """(ouest, sud, est, nord) valides et pas trop grands, sinon None."""
    try:
        w, s, e, n = (float(params[k]) for k in ("w", "s", "e", "n"))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (w, s, e, n)) or not (w < e and s < n):
        return None
    if e - w > MAX_SPAN_DEG or n - s > MAX_SPAN_DEG:
        return None
    if w < -15.2 or e > -7.6 or s < 7.1 or n > 12.8:
        return None
    return w, s, e, n


def level_for_speed(observed_kmh: float, free_kmh: float) -> int:
    """0 fluide, 1 dense, 2 tres dense, selon la vitesse mesuree par rapport a la vitesse libre estimee."""
    if free_kmh <= 0:
        return 0
    ratio = observed_kmh / free_kmh
    return 0 if ratio >= 0.6 else 1 if ratio >= 0.35 else 2


def observed_kmh(info: dict) -> float | None:
    """Vitesse mesuree a retenir : le direct (20 min) l'emporte sur le typique de l'heure."""
    live = info.get("live")
    typical = info.get("typical")
    if live and live[1] > 0:
        return float(live[1])
    if typical and typical[1] > 0:
        return float(typical[1])
    return None


def build_features(rows, snapshot) -> list[dict]:
    """Un troncon = un trait. Les deux sens sont donnes separement : lf/kf = sens de la geometrie (aller),
    lr/kr = sens inverse (retour). `level`/`kmh` = le pire des deux (compatibilite). Un sens sans mesure est absent."""
    from .viago_geometry import _in_conakry, _road_boost
    features = []
    for edge_id, geojson, base_kmh in rows:
        try:
            geometry = json.loads(geojson)
            first = geometry["coordinates"][0]
            base = float(base_kmh) if base_kmh is not None else 30.0
        except (TypeError, ValueError, KeyError, IndexError):
            continue
        free = _road_boost(base) or base
        if _in_conakry(first[0], first[1]):
            free = min(free, 40.0)   # en ville la vitesse libre est plafonnee comme dans le calcul des durees
        senses: dict[int, tuple[int, float]] = {}
        for direction, state in ((0, int(edge_id) * 2), (1, int(edge_id) * 2 + 1)):
            info = snapshot.get(state)
            speed = observed_kmh(info) if info else None
            if speed is None:
                continue
            senses[direction] = (level_for_speed(speed, free), speed)
        if not senses:
            continue
        worst_level, worst_speed = max(senses.values(), key=lambda v: v[0])
        props = {"level": worst_level, "kmh": round(worst_speed)}
        if 0 in senses:
            props["lf"], props["kf"] = senses[0][0], round(senses[0][1])
        if 1 in senses:
            props["lr"], props["kr"] = senses[1][0], round(senses[1][1])
        features.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "LineString",
                                      "coordinates": [[round(p[0], 5), round(p[1], 5)] for p in geometry["coordinates"]]}})
    features.sort(key=lambda f: -f["properties"]["level"])
    return features[:MAX_FEATURES]


class ViagoTrafficMapView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [ClientScopedRateThrottle]
    throttle_scope = "viago_traffic_map"
    http_method_names = ["get", "options"]

    def get(self, request):
        authorization = request.headers.get("Authorization", "")
        expected = getattr(settings, "VIAGO_STAGING_BEARER_TOKEN", "")
        if (not authorization.startswith("Bearer ") or not expected
                or not secrets.compare_digest(authorization[7:], expected)):
            return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
        empty = {"type": "FeatureCollection", "features": []}
        bbox = parse_bbox(request.query_params)
        if bbox is None:
            return Response({"detail": "Invalid area"}, status=status.HTTP_400_BAD_REQUEST)
        if not store.enabled():
            return Response(empty)
        key = tuple(round(v, 3) for v in bbox) + (int(time.time() // CACHE_TTL_S),)
        if key in _CACHE:
            return Response(_CACHE[key])
        snapshot = store.snapshot()
        if not snapshot:
            return Response(empty)
        edge_ids = sorted({state // 2 for state in snapshot})
        try:
            alias = "viago_routing"
            with transaction.atomic(using=alias):
                with connections[alias].cursor() as cursor:
                    cursor.execute("SET TRANSACTION READ ONLY")
                    cursor.execute("SET LOCAL search_path TO extensions, public, maps_routing_stage")
                    cursor.execute("SET LOCAL statement_timeout TO 4000")
                    cursor.execute(EDGE_SQL, [edge_ids, *bbox, MAX_FEATURES * 4])
                    rows = cursor.fetchall()
            payload = {"type": "FeatureCollection", "features": build_features(rows, snapshot)}
        except Exception:  # noqa: BLE001 - la carte du trafic est facultative
            return Response(empty)
        if len(_CACHE) > 64:
            _CACHE.clear()
        _CACHE[key] = payload
        return Response(payload)
