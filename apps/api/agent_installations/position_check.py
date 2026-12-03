"""Contrôle de cohérence de la position GPS d'une pose par rapport à sa commune.

Contrôle indicatif, jamais bloquant : les contours datent de 2021 et le découpage de la Guinée a
évolué en août 2026. Le résultat sert à avertir l'agent et à alerter le superviseur.
"""

from __future__ import annotations

from typing import Any

# Tolérance autour du contour (imprécision des limites officielles).
NEAR_BOUNDARY_M = 2000
# Sans contour : rayon accepté autour de la position de référence (centre de commune ou de préfecture).
REFERENCE_RADIUS_M = 50000

MESSAGES = {
    "ok": "Position cohérente avec la commune.",
    "near": "Position proche de la limite de la commune.",
    "outside": "Position en dehors de la commune attendue.",
    "unknown": "Contrôle impossible : aucune donnée de référence pour cette commune.",
}


def check_position(cursor, *, commune_id: Any, lat: float, lng: float) -> dict[str, Any]:
    """Retourne {status, distance_m, commune_name, basis, message}."""
    if not commune_id:
        return _result("unknown", None, None, "none")

    cursor.execute(
        """
        WITH pt AS (
            SELECT ST_SetSRID(ST_MakePoint(%s::double precision, %s::double precision), 4326)::geography AS g
        )
        SELECT
            c.name,
            c.boundary IS NOT NULL,
            CASE WHEN c.boundary IS NOT NULL THEN ST_Covers(c.boundary, pt.g) END,
            CASE WHEN c.boundary IS NOT NULL THEN ST_Distance(c.boundary, pt.g) END,
            CASE WHEN c.reference_point IS NOT NULL THEN ST_Distance(c.reference_point, pt.g) END
        FROM public.communes c, pt
        WHERE c.id = %s
        """,
        [float(lng), float(lat), commune_id],
    )
    row = cursor.fetchone()
    if row is None:
        return _result("unknown", None, None, "none")

    name, has_boundary, covered, boundary_distance, reference_distance = row

    if has_boundary:
        if covered:
            return _result("ok", 0.0, name, "boundary")
        distance = float(boundary_distance or 0)
        return _result("near" if distance <= NEAR_BOUNDARY_M else "outside", distance, name, "boundary")

    if reference_distance is not None:
        distance = float(reference_distance)
        return _result("ok" if distance <= REFERENCE_RADIUS_M else "outside", distance, name, "reference")

    return _result("unknown", None, name, "none")


def _result(status: str, distance_m: float | None, name: str | None, basis: str) -> dict[str, Any]:
    return {
        "status": status,
        "distance_m": None if distance_m is None else round(distance_m),
        "commune_name": name,
        "basis": basis,
        "message": MESSAGES[status],
    }


def preview_for_task(*, pending_installation_id: str, agent_id: str, lat: float, lng: float) -> dict[str, Any] | None:
    """Pré-contrôle d'une position avant la pose. None si la tâche n'est pas celle de l'agent."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT os.commune_id
            FROM public.pending_installations pi
            LEFT JOIN LATERAL (
                SELECT commune_id FROM public.order_sites
                WHERE order_id = pi.order_id
                ORDER BY sequence_no ASC, id ASC LIMIT 1
            ) os ON TRUE
            WHERE pi.id = %s AND pi.assigned_agent_id = %s
            """,
            [pending_installation_id, agent_id],
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return check_position(cursor, commune_id=row[0], lat=lat, lng=lng)
