"""Affectation d'une balise a une adresse et a un agent par un administrateur,
sans commande client.

Principe : l'administrateur cree une commande « offerte » (montant 0, canal
admin, statut paye) dont le snapshot porte les capacites du forfait choisi.
Le circuit physique existant (balise pre-allouee, adresse privee, demande
d'installation, affectation agent, validation superviseur, publication) est
ensuite reutilise tel quel. Aucun paiement ni facture n'est cree.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from django.utils import timezone

from django.db import connection, transaction

from entitlements import (
    ADMIN_GRANT_PLANS,
    INSTALLATION_REQUIREMENTS_VERSION,
)
from payments.services import (
    _fulfill_physical_installation,
    _lock_single_order_site,
    _resolve_site_commune,
)

from .generic_installation_requests import (
    ensure_customer_order_installation_request,
)
from .physical_installation_workflow import (
    PhysicalWorkflowNotFoundError,
    PhysicalWorkflowStateError,
    assign_physical_installation,
    schedule_physical_installation,
)


class AdminGrantError(RuntimeError):
    pass


def admin_grant_plan_options() -> list[dict[str, str]]:
    return [
        {"value": code, "label": label}
        for code, (label, _cat, _caps) in ADMIN_GRANT_PLANS.items()
    ]


def owner_account_options() -> list[dict[str, str]]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT id::text, COALESCE(NULLIF(full_name, ''), 'Sans nom'),
                   COALESCE(phone, '')
            FROM public.profiles
            WHERE COALESCE(role, 'user') = 'user'
            ORDER BY full_name NULLS LAST
            LIMIT 500
            """
        )
        return [
            {
                "value": row[0],
                "label": f"{row[1]} — {row[2]}" if row[2] else row[1],
            }
            for row in cursor.fetchall()
        ]


def _load_owner(owner_id: str) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT id, full_name, phone
            FROM public.profiles
            WHERE id = %s
            """,
            [owner_id],
        )
        row = cursor.fetchone()
    if row is None:
        raise AdminGrantError("Compte propriétaire introuvable.")
    return {"id": row[0], "full_name": row[1] or "Client", "phone": row[2]}


@transaction.atomic
def grant_installation_without_order(
    *,
    actor_id: str,
    owner_id: str,
    plan_code: str,
    place_name: str,
    place_type: str,
    commune_id: str,
    latitude: float | None = None,
    longitude: float | None = None,
    accuracy_m: float | None = None,
    access_point_note: str | None = None,
    agent_id: str | None = None,
    stock_beacon_id: str | None = None,
    scheduled_at: datetime | None = None,
) -> dict[str, Any]:
    plan = ADMIN_GRANT_PLANS.get(plan_code)
    if plan is None:
        raise AdminGrantError("Forfait inconnu.")
    plan_label, _beacon_category, capabilities = plan

    if latitude is not None and longitude is not None:
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise AdminGrantError("Coordonnées GPS invalides.")
    else:
        latitude = longitude = None
    if not str(place_name or "").strip():
        raise AdminGrantError("Le nom du lieu est obligatoire.")

    owner = _load_owner(owner_id)
    commune = _resolve_site_commune(commune_id=commune_id)
    client_type = (
        "professionnel"
        if plan_code in {"pro_basic", "pro_plus", "multi_sites"}
        else "particulier"
    )
    items = json.dumps(
        [
            {
                "qty": 1,
                "ref": plan_code,
                "code": plan_code,
                "label": plan_label,
                "unit_price_gnf": 0,
                "fulfillment_kind": "physical_installation",
                "capabilities": list(capabilities),
                "installation_requirements_version": (
                    INSTALLATION_REQUIREMENTS_VERSION
                ),
                "origin": "admin_grant",
            }
        ]
    )

    if latitude is None:
        # Position provisoire : centre de la commune. L'agent fixe la position
        # reelle (mesures GPS) lors de l'installation.
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT ST_Y(ST_PointOnSurface(boundary::geometry)),
                       ST_X(ST_PointOnSurface(boundary::geometry))
                FROM public.communes WHERE id = %s AND boundary IS NOT NULL
                """,
                [commune["commune_id"]],
            )
            center = cursor.fetchone()
            if center is None:
                # Pas de contour : centre des adresses deja enregistrees.
                cursor.execute(
                    """
                    SELECT AVG(ST_Y(location::geometry)),
                           AVG(ST_X(location::geometry))
                    FROM public.addresses
                    WHERE commune_id = %s AND location IS NOT NULL
                    HAVING COUNT(*) > 0
                    """,
                    [commune["commune_id"]],
                )
                center = cursor.fetchone()
            if center is None:
                # Dernier repli : centre de la prefecture historique (position tres approximative,
                # a corriger par l'agent a la pose).
                cursor.execute(
                    """
                    SELECT ST_Y(reference_point::geometry), ST_X(reference_point::geometry)
                    FROM public.communes WHERE id = %s AND reference_point IS NOT NULL
                    """,
                    [commune["commune_id"]],
                )
                center = cursor.fetchone()
        if center is None:
            raise AdminGrantError(
                "Aucune position de référence pour cette commune : renseignez les coordonnées GPS."
            )
        latitude, longitude = float(center[0]), float(center[1])

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO public.orders (
                customer_id, offer_code, amount_gnf, recurring_amount_gnf,
                status, items, client_type, full_name, phone,
                nb_adresses, devis_demande, formule_code, formule_label,
                prix_ttc, submitted_at, submission_channel, notes
            )
            VALUES (
                %s, %s, 0, 0, 'pending', %s::jsonb, %s, %s, %s,
                1, FALSE, %s, %s, 0, NOW(), 'admin',
                'Attribution administrateur sans commande client'
            )
            RETURNING id, order_ref
            """,
            [
                owner["id"], plan_code, items, client_type,
                owner["full_name"], owner["phone"], plan_code, plan_label,
            ],
        )
        order_id, order_ref = cursor.fetchone()

        cursor.execute(
            """
            INSERT INTO public.order_sites (
                order_id, sequence_no, place_type, place_name,
                requested_location, location_accuracy_m, commune_id,
                access_point_note, status
            )
            VALUES (
                %s, 1, %s, %s,
                ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography,
                %s, %s, %s, 'pending'
            )
            """,
            [
                order_id, place_type or "other", place_name.strip(),
                longitude, latitude, accuracy_m, commune["commune_id"],
                access_point_note,
            ],
        )

        cursor.execute(
            "UPDATE public.orders SET status = 'paid' WHERE id = %s",
            [order_id],
        )

    site = _lock_single_order_site(order_id=str(order_id))
    fulfillment = _fulfill_physical_installation(
        order_id=order_id,
        order_ref=str(order_ref),
        customer_id=owner["id"],
        customer_phone=owner["phone"],
        site=site,
        commune_code=str(commune["commune_code"]),
        plan_code=plan_code,
    )
    generic = ensure_customer_order_installation_request(
        actor_id=actor_id,
        order_id=str(order_id),
        legacy_pending_installation_id=fulfillment["pending_installation_id"],
        legacy_beacon_id=fulfillment["beacon_id"],
    )

    assignment = None
    if agent_id:
        # Meme circuit que le superviseur : la balise pre-allouee (ou une
        # balise du stock choisie) est reservee a l'agent, qui voit alors
        # la tache dans son portail.
        try:
            assignment = assign_physical_installation(
                pending_installation_id=fulfillment["pending_installation_id"],
                actor_id=actor_id,
                agent_id=agent_id,
                stock_beacon_id=stock_beacon_id or None,
            )
            # L'agent ne peut poser qu'une intervention planifiee.
            schedule_physical_installation(
                pending_installation_id=fulfillment["pending_installation_id"],
                actor_id=actor_id,
                scheduled_at=scheduled_at or timezone.now(),
            )
        except (PhysicalWorkflowStateError, PhysicalWorkflowNotFoundError) as exc:
            raise AdminGrantError(str(exc)) from exc

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO public.audit_logs (actor_id, action, entity, entity_id, after)
            VALUES (%s, 'admin.grant_installation', 'orders', %s,
                    jsonb_build_object('order_ref', %s::text, 'plan', %s::text,
                                       'owner_id', %s::text, 'fulfillment', %s::jsonb))
            """,
            [
                actor_id, order_id, str(order_ref), plan_code,
                str(owner["id"]), json.dumps(fulfillment),
            ],
        )

    return {
        "ok": True,
        "order_ref": str(order_ref),
        "plan": plan_code,
        "fulfillment": fulfillment,
        "generic_installation": generic,
        "assignment": assignment,
    }
