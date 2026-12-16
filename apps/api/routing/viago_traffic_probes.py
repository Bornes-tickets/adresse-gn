"""Reception des mesures de vitesse anonymes de Viago (phase 2, avec consentement de l'utilisateur).

Entree : quelques points {lng, lat, kmh, hdg}. Sortie : rien. Chaque point est rattache a un troncon de route (arete +
sens) puis fondu dans une MOYENNE par troncon (viago_traffic_store). Rien d'autre n'est conserve : ni trajet, ni
identifiant, ni IP, ni coordonnee, ni journal de la requete.
"""
from __future__ import annotations

import math
import secrets
import statistics

from django.conf import settings
from django.db import connections, transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import viago_traffic_store as store
from .viago_throttle import ClientScopedRateThrottle

MAX_SAMPLES = 40
GUINEA_BBOX = (-15.2, 7.1, -7.6, 12.8)  # lng_min, lat_min, lng_max, lat_max
MAX_SNAP_DISTANCE_M = 25.0
MAX_HEADING_DIFF_DEG = 90.0

SNAP_SQL = """
WITH pts AS (
  SELECT t.i, t.lng, t.lat, t.hdg, ST_SetSRID(ST_MakePoint(t.lng, t.lat), 4326) AS g
  FROM unnest(%s::int[], %s::float8[], %s::float8[], %s::float8[]) AS t(i, lng, lat, hdg)
)
SELECT pts.i, c.edge_id, c.dist_m, c.fwd_ok, c.rev_ok,
       degrees(ST_Azimuth(ST_LineInterpolatePoint(c.geom, LEAST(c.frac, 0.98)),
                          ST_LineInterpolatePoint(c.geom, LEAST(c.frac, 0.98) + 0.02))) AS azimuth
FROM pts
CROSS JOIN LATERAL (
  SELECT e.edge_id, e.geom,
         ST_Distance(e.geom::geography, pts.g::geography) AS dist_m,
         ST_LineLocatePoint(e.geom, pts.g) AS frac,
         (cv.cost >= 0) AS fwd_ok, (cv.reverse_cost >= 0) AS rev_ok
  FROM (SELECT edge_id, geom FROM maps_routing_stage.routing_edges
        WHERE geom IS NOT NULL ORDER BY geom <-> pts.g LIMIT 4) AS e
  JOIN maps_routing_stage.routing_edges_car AS cv ON cv.id = e.edge_id
  WHERE cv.cost >= 0 OR cv.reverse_cost >= 0
  ORDER BY dist_m
  LIMIT 1
) AS c
""".strip()


def _number(value, low: float, high: float):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) and low <= value <= high else None


def clean_samples(raw) -> list[dict]:
    """Valide et nettoie la liste recue : au plus MAX_SAMPLES points valides, le reste est ignore."""
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw[:MAX_SAMPLES]:
        if not isinstance(item, dict):
            continue
        lng = _number(item.get("lng"), GUINEA_BBOX[0], GUINEA_BBOX[2])
        lat = _number(item.get("lat"), GUINEA_BBOX[1], GUINEA_BBOX[3])
        kmh = _number(item.get("kmh"), 0.0, store.MAX_KMH)
        hdg = _number(item.get("hdg"), 0.0, 360.0)
        if None in (lng, lat, kmh, hdg):
            continue
        out.append({"lng": lng, "lat": lat, "kmh": kmh, "hdg": hdg % 360.0})
    return out


def _angle_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return 360.0 - d if d > 180.0 else d


def resolve_state(row, heading: float):
    """(edge_id, azimut, sens autorise) -> etat = edge_id*2 + (1 si sens inverse), ou None."""
    _i, edge_id, dist_m, fwd_ok, rev_ok, azimuth = row
    if edge_id is None or dist_m is None or float(dist_m) > MAX_SNAP_DISTANCE_M or azimuth is None:
        return None
    diff = _angle_diff(float(azimuth), heading)
    if diff <= MAX_HEADING_DIFF_DEG and fwd_ok:
        return int(edge_id) * 2
    if diff > 180.0 - MAX_HEADING_DIFF_DEG and rev_ok:
        return int(edge_id) * 2 + 1
    return None


def aggregate(states_and_speeds) -> dict[int, float]:
    """Un seul chiffre par troncon et par requete (mediane) : un envoi ne pese jamais plus d'une mesure par troncon."""
    grouped: dict[int, list[float]] = {}
    for state, kmh in states_and_speeds:
        grouped.setdefault(state, []).append(kmh)
    return {state: statistics.median(values) for state, values in grouped.items()}


def snap_samples(samples: list[dict], alias: str = "viago_routing") -> list[tuple]:
    with transaction.atomic(using=alias):
        with connections[alias].cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SET LOCAL search_path TO extensions, public, maps_routing_stage")
            cursor.execute("SET LOCAL statement_timeout TO 4000")
            cursor.execute(SNAP_SQL, [
                list(range(len(samples))),
                [s["lng"] for s in samples],
                [s["lat"] for s in samples],
                [s["hdg"] for s in samples],
            ])
            return cursor.fetchall()


class ViagoTrafficProbeView(APIView):
    """POST anonyme (via le proxy serveur de l'appli) : renvoie toujours 204, sans rien detailler."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [ClientScopedRateThrottle]
    throttle_scope = "viago_traffic_probe"
    http_method_names = ["post", "options"]

    def post(self, request):
        authorization = request.headers.get("Authorization", "")
        expected = getattr(settings, "VIAGO_STAGING_BEARER_TOKEN", "")
        if (not authorization.startswith("Bearer ") or not expected
                or not secrets.compare_digest(authorization[7:], expected)):
            return Response({"detail": "Unauthorized"}, status=status.HTTP_401_UNAUTHORIZED)
        if not store.enabled():
            return Response(status=status.HTTP_204_NO_CONTENT)
        data = request.data if isinstance(request.data, dict) else {}
        if data.get("profile") not in ("car", "motorcycle"):
            return Response(status=status.HTTP_204_NO_CONTENT)
        samples = clean_samples(data.get("samples"))
        if not samples:
            return Response(status=status.HTTP_204_NO_CONTENT)
        try:
            rows = snap_samples(samples)
            pairs = []
            for row in rows:
                state = resolve_state(row, samples[int(row[0])]["hdg"])
                if state is not None:
                    pairs.append((state, samples[int(row[0])]["kmh"]))
            store.record(aggregate(pairs))
        except Exception:  # noqa: BLE001 - jamais d'erreur detaillee au client
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(status=status.HTTP_204_NO_CONTENT)
