"""Confier plusieurs balises du stock a un agent, sans demande ni commande.

Principe : pour chaque balise recue (V1, en stock), on cree l'attribution
« sans commande client » (voir admin_grant_installation) : l'agent voit la
balise dans sa liste, la pose a l'adresse qu'il determine sur place, puis le
superviseur valide. Chaque balise est traitee dans sa propre transaction : un
echec n'empeche pas les autres.
"""
from __future__ import annotations

from typing import Any

from django.db import connection, transaction

from .admin_grant_installation import (
    AdminGrantError,
    grant_installation_without_order,
)
from .physical_installation_workflow import (
    PhysicalWorkflowNotFoundError,
    PhysicalWorkflowStateError,
)

PLAN_BY_CATEGORY = {
    "residential": "residentiel_standard",
    "residential_plus": "residentiel_premium",
}

MAX_BEACONS = 100


def _load_stock_beacon(beacon_id: str) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT b.id::text, b.public_number, b.category,
                   b.commune_code_at_issue, c.id::text
            FROM public.beacons b
            LEFT JOIN public.communes c
              ON c.code = b.commune_code_at_issue
            WHERE b.id = %s
              AND b.numbering_version = 'v1'
              AND b.status = 'available'
              AND b.assigned_agent_id IS NULL
              AND b.lot_id IS NOT NULL
            """,
            [beacon_id],
        )
        row = cursor.fetchone()
    if row is None:
        raise PhysicalWorkflowNotFoundError(
            "Balise introuvable ou plus disponible en stock."
        )
    return {
        "id": row[0],
        "public_number": row[1],
        "category": row[2],
        "commune_code": row[3],
        "commune_id": row[4],
    }


def hand_over_beacons(
    *,
    actor_id: str,
    agent_id: str,
    beacon_ids: list[str],
) -> dict[str, Any]:
    ids = list(dict.fromkeys(str(b) for b in beacon_ids if str(b).strip()))
    if not ids:
        raise PhysicalWorkflowStateError("Sélectionnez au moins une balise.")
    if len(ids) > MAX_BEACONS:
        raise PhysicalWorkflowStateError(
            f"Maximum {MAX_BEACONS} balises à la fois."
        )

    done: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []

    for beacon_id in ids:
        label = beacon_id[:8]
        try:
            with transaction.atomic():
                beacon = _load_stock_beacon(beacon_id)
                label = str(beacon["public_number"])
                plan_code = PLAN_BY_CATEGORY.get(str(beacon["category"]))
                if plan_code is None:
                    raise PhysicalWorkflowStateError(
                        "Catégorie non posable sur le terrain."
                    )
                if not beacon["commune_id"]:
                    raise PhysicalWorkflowStateError(
                        "Commune d'émission introuvable pour cette balise."
                    )
                result = grant_installation_without_order(
                    actor_id=str(actor_id),
                    owner_id=str(actor_id),
                    plan_code=plan_code,
                    place_name=f"Balise {beacon['public_number']} à poser",
                    place_type="other",
                    commune_id=str(beacon["commune_id"]),
                    agent_id=str(agent_id),
                    stock_beacon_id=str(beacon["id"]),
                )
            done.append(
                {"beacon": label, "order_ref": str(result.get("order_ref", ""))}
            )
        except (
            AdminGrantError,
            PhysicalWorkflowNotFoundError,
            PhysicalWorkflowStateError,
        ) as exc:
            failed.append({"beacon": label, "error": str(exc)})

    return {
        "ok": not failed,
        "status": "handed_over" if done else "failed",
        "agent_id": str(agent_id),
        "done_count": len(done),
        "failed_count": len(failed),
        "done": done,
        "failed": failed,
    }
