"""Conservative graph-junction manoeuvres for isolated Viago routing.

Never classify bends inside an edge as turns; only a verified, connected
change of underlying OSM way may be eligible. When metadata is unavailable,
return no instructions. This is graph-derived guidance, not certified road
signage/turn-restriction coverage.
"""
from __future__ import annotations

import math

TOPOLOGY_SQL = """
SELECT edge_id, way_id, source, target
FROM maps_routing_stage.routing_edges
WHERE edge_id = ANY(%s::bigint[])
"""

WAYS_SQL = """
SELECT way_id, junction, name
FROM maps_routing_stage.routing_ways
WHERE way_id = ANY(%s::bigint[])
"""

# Non-ring edges leaving a ring node, drivable outward (car view).
EXITS_SQL = """
SELECT e.source, e.target, e.way_id, pv.cost, pv.reverse_cost
FROM maps_routing_stage.routing_edges AS e
JOIN maps_routing_stage.routing_edges_car AS pv ON pv.id = e.edge_id
WHERE e.source = ANY(%s::bigint[]) OR e.target = ANY(%s::bigint[])
"""

RING_JUNCTIONS = ("roundabout", "circular")

SPEED_SQL = """
SELECT way_id, maxspeed, highway
FROM maps_routing_stage.routing_ways
WHERE way_id = ANY(%s::bigint[])
"""


# Vitesses ESTIMEES par type de route quand OSM n'indique pas de limite (affichees avec « ~ »).
DEFAULT_KMH = {
    "motorway": 110, "motorway_link": 60, "trunk": 90, "trunk_link": 50,
    "primary": 70, "primary_link": 50, "secondary": 60, "secondary_link": 40,
    "tertiary": 50, "tertiary_link": 40, "unclassified": 40, "residential": 40,
    "living_street": 20, "service": 20,
}


def _parse_kmh(value):
    """Limite en km/h depuis un tag OSM maxspeed ('50', '50 km/h') ; None sinon (mph, 'FR:urban', ...)."""
    if value is None:
        return None
    text = str(value).strip().lower().replace("km/h", "").strip()
    if not text.isdigit():
        return None
    kmh = int(text)
    return kmh if 10 <= kmh <= 140 else None


def _limit_fields(limit):
    return {"limit_kmh": limit[0], "limit_estimated": limit[1]}


def _way_limits(cursor, way_ids):
    """{way_id: (km/h, estimee)} ; {} en cas d'echec ou de forme inattendue."""
    try:
        cursor.execute(SPEED_SQL, [sorted(way_ids)])
        limits = {}
        for row in cursor.fetchall():
            if len(row) != 3:
                return {}
            kmh = _parse_kmh(row[1])
            if kmh is not None:
                limits[int(row[0])] = (kmh, False)
            elif row[2] in DEFAULT_KMH:
                limits[int(row[0])] = (DEFAULT_KMH[row[2]], True)
        return limits
    except Exception:
        return {}


def _way_meta(cursor, way_ids):
    """{way_id: (junction, name)}; {} on any failure or unexpected shape."""
    try:
        cursor.execute(WAYS_SQL, [sorted(way_ids)])
        meta = {}
        for row in cursor.fetchall():
            if len(row) != 3:
                return {}
            meta[int(row[0])] = (row[1], row[2])
        return meta
    except Exception:
        return {}


def _outward_exits(cursor, nodes, ring_ways):
    """{node: number of drivable non-ring edges leaving it}; None if unknown."""
    try:
        cursor.execute(EXITS_SQL, [sorted(nodes), sorted(nodes)])
        counts = {n: 0 for n in nodes}
        for row in cursor.fetchall():
            if len(row) != 5:
                return None
            source, target, wid, cost, rcost = row
            if int(wid) in ring_ways:
                continue
            if int(source) in counts and cost is not None and float(cost) >= 0:
                counts[int(source)] += 1
            if int(target) in counts and rcost is not None and float(rcost) >= 0:
                counts[int(target)] += 1
        return counts
    except Exception:
        return None


def _bearing(a, b):
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    delta = math.radians(b[0] - a[0])
    x = math.sin(delta) * math.cos(lat2)
    y = math.cos(lat1)*math.sin(lat2) - math.sin(lat1)*math.cos(lat2)*math.cos(delta)
    return math.degrees(math.atan2(x, y))


def _turn_difference(first, second):
    return (second - first + 180) % 360 - 180


def _haversine(a, b):
    r = 6371008.8
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dp, dl = lat2-lat1, math.radians(b[0]-a[0])
    h = math.sin(dp/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dl/2)**2
    return 2*r*math.asin(min(1.0, math.sqrt(h)))


def graph_maneuvers(*, portions, segments, total_m, db_connection):
    """Return conservative junction guidance or [] if any evidence is missing.

    portions: [(directed_state_id, start_fraction, end_fraction)]
    segments: [(directed_coordinates, verified_length_m)]
    """
    if not portions or len(portions) != len(segments) or len(portions) > 20000:
        return []
    if not math.isfinite(total_m) or total_m < 0:
        return []
    ids = sorted({int(p[0]) // 2 for p in portions})
    with db_connection.cursor() as cursor:
        cursor.execute(TOPOLOGY_SQL, [ids])
        rows = cursor.fetchall()
    edges = {}
    for row in rows:
        if len(row) < 4 or any(value is None for value in row[:4]):
            return []
        eid, wid, source, target = (int(v) for v in row[:4])
        if eid in edges:
            return []
        edges[eid] = (wid, source, target)
    if any(eid not in edges for eid in ids):
        return []
    with db_connection.cursor() as cursor:
        meta = _way_meta(cursor, {e[0] for e in edges.values()})
        limits = _way_limits(cursor, {e[0] for e in edges.values()})
        ring_ways = {w for w, (j, _n) in meta.items() if j in RING_JUNCTIONS}
        # Roundabout runs: consecutive ring portions entered from a non-ring way.
        runs = []
        k = 1
        n = len(portions)
        while k < n:
            if int(portions[k][0]) // 2 in edges and edges[int(portions[k][0]) // 2][0] in ring_ways \
                    and edges[int(portions[k-1][0]) // 2][0] not in ring_ways:
                m = k
                while m + 1 < n and edges[int(portions[m+1][0]) // 2][0] in ring_ways:
                    m += 1
                if m + 1 < n:  # route must leave the ring (else no exit to announce)
                    runs.append((k, m))
                k = m + 1
            else:
                k += 1
        ring_nodes = set()
        for (a, b) in runs:
            for q in range(a, b):
                st = int(portions[q][0]); r = edges[st // 2]
                ring_nodes.add(r[1] if st % 2 else r[2])
        exit_counts = _outward_exits(cursor, ring_nodes, ring_ways) if ring_nodes else {}
    run_at = {a: b for (a, b) in runs}
    ring_idx = set()
    for (a, b) in runs:
        ring_idx.update(range(a, b + 1))

    result = []
    cumulative = 0.0
    leg_len = {}

    def take_limit():
        """Limite du troncon qui MENE a la manoeuvre (voie la plus longue du troncon), puis remise a zero."""
        known = {w: l for w, l in leg_len.items() if w in limits}
        leg_len.clear()
        if not known:
            return (None, False)
        return limits[max(known, key=known.get)]
    for i in range(len(portions)-1):
        state = int(portions[i][0]); next_state = int(portions[i+1][0])
        road_a = edges[state//2]; road_b = edges[next_state//2]
        line_a, length_a = segments[i]
        line_b, length_b = segments[i+1]
        if (len(line_a) < 2 or len(line_b) < 2 or
            not math.isfinite(length_a) or length_a < 0 or
            not math.isfinite(length_b) or length_b < 0):
            return []
        cumulative += length_a
        leg_len[road_a[0]] = leg_len.get(road_a[0], 0.0) + length_a
        if (i + 1) in run_at and exit_counts is not None:
            b = run_at[i + 1]
            skipped = 0
            for q in range(i + 1, b):
                st = int(portions[q][0]); r = edges[st // 2]
                node = r[1] if st % 2 else r[2]
                if exit_counts.get(node, 0) > 0:
                    skipped += 1
            nxt = edges[int(portions[b + 1][0]) // 2][0]
            result.append({"kind": "roundabout", "modifier": None, "exit": skipped + 1,
                           **_limit_fields(take_limit()),
                           "distance_from_start_m": round(min(total_m, cumulative), 2),
                           "street_name": (meta.get(nxt) or (None, None))[1] or None})
        if i in ring_idx or (i + 1) in ring_idx:
            # Entry/exit/ring-internal changes are covered by the roundabout instruction.
            pass
        # Verify actual graph-node continuity, not only drawn geometry.
        end_node = road_a[1] if state % 2 else road_a[2]
        start_node = road_b[2] if next_state % 2 else road_b[1]
        if end_node != start_node or _haversine(line_a[-1], line_b[0]) > 3.0:
            return []
        # Do not call a bend in the same way a 'turn'.
        if road_a[0] == road_b[0] or i in ring_idx or (i + 1) in ring_idx:
            continue
        # Bearings use last/first actual distinct metres, never route-wide polyline curvature.
        incoming = next((p for p in reversed(line_a[:-1]) if _haversine(p, line_a[-1]) >= 3), None)
        outgoing = next((p for p in line_b[1:] if _haversine(line_b[0], p) >= 3), None)
        if incoming is None or outgoing is None:
            continue
        angle = _turn_difference(_bearing(incoming, line_a[-1]),
                                 _bearing(line_b[0], outgoing))
        if not math.isfinite(angle) or abs(angle) < 40 or abs(angle) > 145:
            continue
        # Clockwise positive -> right; anticlockwise -> left.
        result.append({"kind": "turn", "modifier": "right" if angle > 0 else "left",
                       **_limit_fields(take_limit()),
                       "distance_from_start_m": round(min(total_m, cumulative), 2),
                       "street_name": (meta.get(road_b[0]) or (None, None))[1] or None})
        if len(result) >= 498:
            break
    # Arrival is the verified end of the route, not a guessed manoeuvre.
    if total_m > 0:
        last_len = segments[-1][1]
        leg_len[edges[int(portions[-1][0]) // 2][0]] = leg_len.get(edges[int(portions[-1][0]) // 2][0], 0.0) + (last_len if math.isfinite(last_len) and last_len > 0 else 0.0)
        result.append({"kind": "arrive", "modifier": None, **_limit_fields(take_limit()),
                       "distance_from_start_m": round(total_m, 2), "street_name": None})
    return result
