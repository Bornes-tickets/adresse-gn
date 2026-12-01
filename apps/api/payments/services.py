from __future__ import annotations
import re

import os
from typing import Any

from numbering import (
    NumberingError,
    next_v1_beacon_number,
    validate_commune_code,
    verhoeff_check_digit,
)
from uuid import uuid4

from django.db import connection, transaction

from entitlements import (
    fulfillment_kind_from_order_items,
    installation_requirements_from_order_items,
)

from backoffice.generic_installation_requests import (
    ensure_customer_order_installation_request,
)


class PaymentError(Exception):
    code = "PAYMENT_ERROR"


class PaymentOrderNotFoundError(PaymentError):
    code = "ORDER_NOT_FOUND"


class PaymentOrderNotPayableError(PaymentError):
    code = "ORDER_NOT_PAYABLE"


class PaymentAlreadyPaidError(PaymentError):
    code = "ORDER_ALREADY_PAID"


def _dict_one(cursor) -> dict[str, Any] | None:
    row = cursor.fetchone()

    if row is None:
        return None

    columns = [
        column.name
        for column in cursor.description
    ]

    return dict(
        zip(columns, row)
    )


def payment_methods() -> list[dict[str, Any]]:
    return [
        {
            "code": "manual",
            "label": "Paiement manuel",
            "enabled": True,
            "description": (
                "Paiement par espèces ou virement, "
                "puis validation par l'équipe Adresse GN."
            ),
        },
        {
            "code": "orange",
            "label": "Orange Money",
            "enabled": False,
            "description": "Activation fournisseur différée.",
        },
        {
            "code": "mtn",
            "label": "MTN Mobile Money",
            "enabled": False,
            "description": "Activation fournisseur différée.",
        },
    ]


def _load_owned_order(
    *,
    user_id: str,
    order_ref: str,
    for_update: bool = False,
) -> dict[str, Any]:
    lock = (
        " FOR UPDATE"
        if for_update
        else ""
    )

    with connection.cursor() as cursor:
        cursor.execute(
            (
                """
                SELECT
                    o.id,
                    o.order_ref,
                    o.customer_id,
                    o.offer_code,
                    o.amount_gnf,
                    o.status,
                    o.items,
                    o.payment_method,
                    o.devis_demande,
                    o.created_at
                FROM public.orders o
                WHERE
                    o.order_ref = %s
                    AND o.customer_id = %s
                LIMIT 1
                """
                + lock
            ),
            [
                order_ref,
                user_id,
            ],
        )

        order = _dict_one(cursor)

    if order is None:
        raise PaymentOrderNotFoundError(
            "Commande introuvable."
        )

    return order


def _latest_payment(
    order_id: str,
) -> dict[str, Any] | None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                provider,
                status,
                external_ref,
                amount_gnf,
                paid_at,
                created_at
            FROM public.payments
            WHERE order_id = %s
            ORDER BY
                created_at DESC,
                id DESC
            LIMIT 1
            """,
            [order_id],
        )

        return _dict_one(cursor)


def _latest_invoice(
    order_id: str,
) -> dict[str, Any] | None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                number,
                pdf_url,
                status,
                issued_at
            FROM public.invoices
            WHERE order_id = %s
            ORDER BY
                issued_at DESC NULLS LAST,
                id DESC
            LIMIT 1
            """,
            [order_id],
        )

        return _dict_one(cursor)


def get_payment_order(
    *,
    user_id: str,
    order_ref: str,
) -> dict[str, Any]:
    order = _load_owned_order(
        user_id=user_id,
        order_ref=order_ref,
    )

    return {
        "id": str(order["id"]),
        "order_ref": str(order["order_ref"]),
        "offer_code": order["offer_code"],
        "amount_gnf": int(
            order["amount_gnf"]
            or 0
        ),
        "status": order["status"],
        "items": _normalize_order_items(
            order["items"]
        ),
        "payment_method": order["payment_method"],
        "devis_demande": bool(
            order["devis_demande"]
        ),
        "created_at": order["created_at"],
        "payment": _latest_payment(
            str(order["id"])
        ),
        "invoice": _latest_invoice(
            str(order["id"])
        ),
    }


def _manual_action(
    *,
    order_ref: str,
    amount_gnf: int,
) -> dict[str, Any]:
    whatsapp = str(
        os.environ.get(
            "MANUAL_WHATSAPP_NUMBER",
            "",
        )
        or ""
    ).strip()

    instructions = (
        "Votre demande de paiement manuel est enregistrée. "
        f"Référence : {order_ref}. "
        f"Montant : {amount_gnf:,} GNF. "
        "Le règlement peut être finalisé par espèces ou virement. "
        "Conservez la référence de commande pour la validation."
    ).replace(
        ",",
        " ",
    )

    return {
        "type": "manual",
        "instructions": instructions,
        "whatsapp_number": (
            whatsapp
            if whatsapp
            else None
        ),
    }


@transaction.atomic
def initiate_manual_payment(
    *,
    user_id: str,
    order_ref: str,
) -> dict[str, Any]:
    order = _load_owned_order(
        user_id=user_id,
        order_ref=order_ref,
        for_update=True,
    )

    if bool(
        order["devis_demande"]
    ):
        raise PaymentOrderNotPayableError(
            "Cette commande est sur devis."
        )

    amount_gnf = int(
        order["amount_gnf"]
        or 0
    )

    if amount_gnf <= 0:
        raise PaymentOrderNotPayableError(
            "Cette commande n'a pas de montant payable."
        )

    order_status = str(
        order["status"]
        or ""
    )

    if order_status == "paid":
        raise PaymentAlreadyPaidError(
            "Cette commande est déjà payée."
        )

    if order_status != "pending":
        raise PaymentOrderNotPayableError(
            "Cette commande ne peut pas être payée dans son état actuel."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                provider,
                status,
                external_ref,
                amount_gnf,
                paid_at,
                created_at
            FROM public.payments
            WHERE
                order_id = %s
                AND provider = 'manual'
                AND status = 'pending'
            ORDER BY
                created_at DESC,
                id DESC
            LIMIT 1
            """,
            [order["id"]],
        )

        existing = _dict_one(cursor)

        created = False

        if existing is None:
            intent_id = (
                f"manual_{order_ref}_"
                f"{uuid4().hex[:12]}"
            )

            cursor.execute(
                """
                INSERT INTO public.payments (
                    order_id,
                    provider,
                    amount_gnf,
                    status,
                    intent_id
                )
                VALUES (
                    %s,
                    'manual',
                    %s,
                    'pending',
                    %s
                )
                RETURNING
                    id,
                    provider,
                    status,
                    external_ref,
                    amount_gnf,
                    paid_at,
                    created_at
                """,
                [
                    order["id"],
                    amount_gnf,
                    intent_id,
                ],
            )

            existing = _dict_one(cursor)
            created = True

    if existing is None:
        raise PaymentError(
            "Impossible d'initialiser le paiement manuel."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.orders
            SET payment_method = 'manual'
            WHERE
                id = %s
                AND payment_method IS DISTINCT FROM 'manual'
            """,
            [order["id"]],
        )

    return {
        "payment": existing,
        "created": created,
        "action": _manual_action(
            order_ref=str(
                order["order_ref"]
            ),
            amount_gnf=amount_gnf,
        ),
    }


class SalesPaymentError(PaymentError):
    code = "SALES_PAYMENT_ERROR"


class SalesPaymentNotFoundError(SalesPaymentError):
    code = "PAYMENT_NOT_FOUND"


class SalesPaymentStateError(SalesPaymentError):
    code = "PAYMENT_STATE_INVALID"


def list_sales_payments(
    *,
    status_filter: str = "pending",
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    allowed_statuses = {
        "all",
        "pending",
        "success",
        "failed",
        "refunded",
        "actionable",
    }

    normalized_status = str(
        status_filter or "pending"
    ).strip().lower()

    if normalized_status not in allowed_statuses:
        raise SalesPaymentStateError(
            "Statut de paiement invalide."
        )

    safe_page = max(1, int(page or 1))
    safe_page_size = min(100, max(1, int(page_size or 25)))
    offset = (safe_page - 1) * safe_page_size
    params: list[Any] = []

    if normalized_status == "actionable":
        where = """
        WHERE
            p.provider = 'manual'
            AND (
                p.status = 'pending'
                OR (
                    p.status = 'success'
                    AND (
                        i.id IS NULL
                        OR NULLIF(
                            BTRIM(COALESCE(i.pdf_url, '')),
                            ''
                        ) IS NULL
                    )
                )
            )
        """
    elif normalized_status == "all":
        where = ""
    else:
        where = "WHERE p.status = %s"
        params.append(normalized_status)

    from_sql = """
        FROM public.payments p
        JOIN public.orders o
          ON o.id = p.order_id
        LEFT JOIN public.profiles pr
          ON pr.id = o.customer_id
        LEFT JOIN public.invoices i
          ON i.order_id = o.id
    """

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COUNT(*)
            {from_sql}
            {where}
            """,
            params,
        )
        total = int(cursor.fetchone()[0])

        cursor.execute(
            f"""
            SELECT
                p.id,
                p.provider,
                p.status,
                p.amount_gnf,
                p.external_ref,
                p.paid_at,
                p.created_at,
                o.order_ref,
                o.offer_code,
                o.status AS order_status,
                o.created_at AS order_created_at,
                o.notes,
                pr.full_name,
                pr.phone,
                i.id AS invoice_id,
                i.number AS invoice_number,
                i.pdf_url AS invoice_pdf_url,
                CASE
                    WHEN p.provider = 'manual'
                         AND p.status = 'pending'
                        THEN 'pending_confirmation'
                    WHEN p.provider = 'manual'
                         AND p.status = 'success'
                         AND i.id IS NULL
                        THEN 'db_pending_retry'
                    WHEN p.provider = 'manual'
                         AND p.status = 'success'
                         AND i.id IS NOT NULL
                         AND NULLIF(
                             BTRIM(COALESCE(i.pdf_url, '')),
                             ''
                         ) IS NULL
                        THEN 'storage_pending_retry'
                    WHEN p.provider = 'manual'
                         AND p.status = 'success'
                         AND NULLIF(
                             BTRIM(COALESCE(i.pdf_url, '')),
                             ''
                         ) IS NOT NULL
                        THEN 'published'
                    ELSE NULL
                END AS invoice_state
            {from_sql}
            {where}
            ORDER BY
                p.created_at DESC,
                p.id DESC
            LIMIT %s
            OFFSET %s
            """,
            [*params, safe_page_size, offset],
        )
        rows = cursor.fetchall()

    items = [
        {
            "id": str(row[0]),
            "provider": row[1],
            "status": row[2],
            "amount_gnf": int(row[3] or 0),
            "external_ref": row[4],
            "paid_at": row[5],
            "payment_created_at": row[6],
            "order_ref": row[7],
            "offer_code": row[8],
            "order_status": row[9],
            "order_created_at": row[10],
            "notes": row[11],
            "client": row[12] or "Client",
            "client_phone": row[13],
            "invoice_id": str(row[14]) if row[14] is not None else None,
            "invoice_number": row[15],
            "invoice_pdf_url": row[16],
            "invoice_state": row[17],
        }
        for row in rows
    ]

    return {
        "total": total,
        "page": safe_page,
        "page_size": safe_page_size,
        "items": items,
    }

@transaction.atomic
def reject_manual_payment(
    *,
    actor_id: str,
    payment_id: str,
    reason: str,
) -> dict[str, Any]:
    clean_reason = str(
        reason or ""
    ).strip()

    if len(clean_reason) < 3:
        raise SalesPaymentStateError(
            "Motif de rejet obligatoire."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                p.id,
                p.order_id,
                p.provider,
                p.status,
                o.customer_id,
                o.order_ref
            FROM public.payments p
            JOIN public.orders o
              ON o.id = p.order_id
            WHERE p.id = %s
            FOR UPDATE OF p, o
            """,
            [payment_id],
        )

        row = cursor.fetchone()

        if row is None:
            raise SalesPaymentNotFoundError(
                "Paiement introuvable."
            )

        (
            selected_payment_id,
            order_id,
            provider,
            payment_status,
            customer_id,
            order_ref,
        ) = row

        if payment_status != "pending":
            raise SalesPaymentStateError(
                "Ce paiement n'est plus en attente."
            )

        if provider != "manual":
            raise SalesPaymentStateError(
                "Seuls les paiements manuels peuvent être rejetés dans cette phase."
            )

        cursor.execute(
            """
            UPDATE public.payments
            SET status = 'failed'
            WHERE id = %s
            """,
            [selected_payment_id],
        )

        cursor.execute(
            """
            UPDATE public.orders
            SET
                status = 'cancelled',
                notes = %s
            WHERE id = %s
            """,
            [
                clean_reason,
                order_id,
            ],
        )

        notification_id = None

        if customer_id is not None:
            cursor.execute(
                """
                INSERT INTO public.notifications (
                    user_id,
                    type,
                    payload
                )
                VALUES (
                    %s,
                    'payment_rejected',
                    jsonb_build_object(
                        'order_ref',
                        %s,
                        'motif',
                        %s,
                        'message',
                        %s
                    )
                )
                RETURNING id
                """,
                [
                    customer_id,
                    order_ref,
                    clean_reason,
                    (
                        "Votre paiement pour la commande "
                        f"{order_ref} n'a pas pu être validé : "
                        f"{clean_reason}"
                    ),
                ],
            )

            notification_id = (
                cursor.fetchone()[0]
            )

        cursor.execute(
            """
            INSERT INTO public.audit_logs (
                actor_id,
                action,
                entity,
                entity_id,
                after
            )
            VALUES (
                %s,
                'payment.reject',
                'payments',
                %s,
                jsonb_build_object(
                    'motif',
                    %s,
                    'order_ref',
                    %s
                )
            )
            RETURNING id
            """,
            [
                actor_id,
                selected_payment_id,
                clean_reason,
                order_ref,
            ],
        )

        audit_id = cursor.fetchone()[0]

    return {
        "ok": True,
        "payment_id": str(
            selected_payment_id
        ),
        "order_ref": str(
            order_ref
        ),
        "notification_id": (
            str(notification_id)
            if notification_id is not None
            else None
        ),
        "audit_id": str(
            audit_id
        ),
    }


# ============================================================
# PHASE 15G2B8-R1 — confirmation manuelle / fulfillment DB core
# ============================================================

class SalesPaymentConfirmError(SalesPaymentError):
    code = "PAYMENT_CONFIRM_ERROR"


class SalesPaymentConfirmStateError(SalesPaymentConfirmError):
    code = "PAYMENT_CONFIRM_STATE_INVALID"


class SalesPaymentFulfillmentError(SalesPaymentConfirmError):
    code = "PAYMENT_FULFILLMENT_INVALID"


_ADDRESS_CATEGORY_BY_PLACE_TYPE = {
    "residential": "habitation",
    "business": "commerce",
    "company": "entreprise",
    "other": "other",
}

_CANONICAL_FULFILLMENTS = {
    "digital_address",
    "physical_installation",
}


def _normalize_order_items(
    value: Any,
) -> list[dict[str, Any]]:
    candidate = value

    if isinstance(candidate, str):
        try:
            candidate = __import__("json").loads(
                candidate
            )
        except (TypeError, ValueError):
            return []

    if isinstance(candidate, tuple):
        candidate = list(candidate)

    if isinstance(candidate, list):
        return [
            item
            for item in candidate
            if isinstance(item, dict)
        ]

    return []


def _validate_fulfillment_items(
    *,
    items: Any,
    fulfillment_kind: str,
) -> list[dict[str, Any]]:
    normalized = _normalize_order_items(
        items
    )

    if not normalized:
        raise SalesPaymentFulfillmentError(
            "La commande ne contient aucun item canonique."
        )

    for item in normalized:
        item_kind = str(
            item.get("fulfillment_kind")
            or ""
        ).strip()

        if item_kind != fulfillment_kind:
            raise SalesPaymentFulfillmentError(
                "Le fulfillment des items ne correspond pas au plan."
            )

        qty = int(
            item.get("qty")
            or 0
        )

        if qty != 1:
            raise SalesPaymentFulfillmentError(
                "15G2B8 ne prend en charge qu'un site par commande."
            )

    if len(normalized) != 1:
        raise SalesPaymentFulfillmentError(
            "15G2B8 ne prend en charge qu'un item canonique par commande."
        )

    return normalized


def _payment_order_contract_from_items(
    *,
    items: Any,
) -> dict[str, Any]:
    """
    Resolve payment-critical purchase metadata only from
    the immutable orders.items snapshot.
    """

    fulfillment_kind = (
        fulfillment_kind_from_order_items(
            items
        )
    )

    if (
        fulfillment_kind
        not in _CANONICAL_FULFILLMENTS
    ):
        raise SalesPaymentFulfillmentError(
            "Fulfillment absent, non canonique ou historique "
            "dans le snapshot achet?."
        )

    normalized = _validate_fulfillment_items(
        items=items,
        fulfillment_kind=fulfillment_kind,
    )

    item = normalized[0]

    plan_code = str(
        item.get("code")
        or item.get("ref")
        or ""
    ).strip()

    if (
        fulfillment_kind
        == "physical_installation"
        and not plan_code
    ):
        raise SalesPaymentFulfillmentError(
            "Le snapshot physique ne contient aucun code de plan achet?."
        )

    return {
        "fulfillment_kind": fulfillment_kind,
        "plan_code": plan_code,
        "item": item,
    }


def _require_physical_installation_v1(
    *,
    items: Any,
) -> dict[str, Any]:
    """
    Pending physical payments must carry the immutable V1
    installation contract before any site lock or preallocation.
    """

    try:
        requirements = (
            installation_requirements_from_order_items(
                items
            )
        )
    except (
        TypeError,
        ValueError,
        RuntimeError,
    ) as exc:
        raise SalesPaymentFulfillmentError(
            "Le contrat d'installation physique V1 du snapshot "
            "est invalide."
        ) from exc

    if requirements is None:
        raise SalesPaymentFulfillmentError(
            "Le contrat d'installation physique V1 est absent "
            "du snapshot achet?."
        )

    return requirements


def _load_confirmation_result(
    *,
    order_id: str,
    fulfillment_kind: str,
) -> dict[str, Any]:
    if fulfillment_kind == "digital_address":
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    b.id,
                    b.public_number,
                    a.id
                FROM public.orders o
                JOIN public.beacons b
                  ON b.id = o.beacon_id
                JOIN public.addresses a
                  ON a.beacon_id = b.id
                WHERE o.id = %s
                LIMIT 1
                """,
                [order_id],
            )

            row = cursor.fetchone()

        if row is None:
            raise SalesPaymentConfirmStateError(
                "Paiement déjà confirmé mais adresse numérique introuvable."
            )

        return {
            "fulfillment_kind": "digital_address",
            "beacon_id": str(row[0]),
            "public_number": str(row[1]),
            "address_id": str(row[2]),
        }

    if fulfillment_kind == "physical_installation":
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    pi.id,
                    pi.beacon_id,
                    pi.status AS pending_installation_status,
                    b.public_number,
                    a.id AS address_id
                FROM public.pending_installations pi
                JOIN public.beacons b
                  ON b.id = pi.beacon_id
                JOIN public.addresses a
                  ON a.beacon_id = b.id
                WHERE pi.order_id = %s
                LIMIT 1
                """,
                [order_id],
            )

            row = cursor.fetchone()

        if row is None:
            raise SalesPaymentConfirmStateError(
                "Paiement déjà confirmé mais pré-allocation physique introuvable."
            )

        return {
            "fulfillment_kind": "physical_installation",
            "pending_installation_id": str(row[0]),
            "beacon_id": str(row[1]),
            "pending_installation_status": str(row[2]),
            "public_number": str(row[3]),
            "address_id": str(row[4]),
        }

    raise SalesPaymentFulfillmentError(
        "Fulfillment non pris en charge."
    )


def _lock_single_order_site(
    *,
    order_id: str,
) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                sequence_no,
                place_type,
                place_name,
                requested_location,
                location_accuracy_m,
                commune_id,
                district_id,
                sector_id,
                address_line,
                access_point_note,
                beacon_id,
                status
            FROM public.order_sites
            WHERE order_id = %s
            ORDER BY sequence_no
            FOR UPDATE
            """,
            [order_id],
        )

        rows = cursor.fetchall()

        if len(rows) != 1:
            raise SalesPaymentFulfillmentError(
                "La commande doit contenir exactement un site."
            )

        columns = [
            column.name
            for column in cursor.description
        ]

    return dict(
        zip(
            columns,
            rows[0],
        )
    )


def _resolve_site_commune(
    *,
    commune_id,
) -> dict[str, Any]:
    if commune_id is None:
        raise SalesPaymentFulfillmentError(
            "La commune est obligatoire avant confirmation."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                c.id,
                c.is_active,
                c.code
            FROM public.communes c
            WHERE c.id = %s
            LIMIT 1
            """,
            [commune_id],
        )

        row = cursor.fetchone()

    if row is None:
        raise SalesPaymentFulfillmentError(
            "Commune introuvable."
        )

    if not bool(row[1]):
        raise SalesPaymentFulfillmentError(
            "La commune sélectionnée est inactive."
        )

    commune_code = str(
        row[2]
        or ""
    ).strip().upper()

    if not re.fullmatch(
        r"[A-Z]{3}[0-9]{2}",
        commune_code,
    ):
        raise SalesPaymentFulfillmentError(
            "Code officiel de commune absent ou invalide."
        )

    return {
        "commune_id": row[0],
        "commune_code": commune_code,
    }


def _verhoeff_check_digit(
    national_id: str,
) -> str:
    try:
        return verhoeff_check_digit(
            national_id
        )
    except NumberingError as exc:
        raise SalesPaymentFulfillmentError(
            str(exc)
        ) from exc


def _next_v1_beacon_number(
    *,
    commune_code: str,
) -> dict[str, str]:
    try:
        clean_commune_code = validate_commune_code(
            commune_code
        )

        with connection.cursor() as cursor:
            return next_v1_beacon_number(
                cursor,
                commune_code=clean_commune_code,
            )
    except NumberingError as exc:
        raise SalesPaymentFulfillmentError(
            str(exc)
        ) from exc


def _fulfill_digital_address(
    *,
    order_id,
    order_ref: str,
    customer_id,
    site: dict[str, Any],
    commune_code: str,
) -> dict[str, Any]:
    if site["requested_location"] is None:
        raise SalesPaymentFulfillmentError(
            "La position GPS est obligatoire avant confirmation."
        )

    if site["beacon_id"] is not None:
        raise SalesPaymentFulfillmentError(
            "Le site possède déjà une balise."
        )

    numbering = _next_v1_beacon_number(
        commune_code=commune_code
    )

    public_number = numbering["public_number"]

    place_type = str(
        site.get("place_type") or "other"
    ).strip().lower()

    address_category = _ADDRESS_CATEGORY_BY_PLACE_TYPE.get(
        place_type,
        "other",
    )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO public.beacons (
                public_number,
                status,
                category,
                lot_id,
                activated_at,
                national_id,
                check_digit,
                commune_code_at_issue,
                numbering_version
            )
            VALUES (
                %s,
                'active',
                'digital_only',
                NULL,
                NOW(),
                %s,
                %s,
                %s,
                'v1'
            )
            RETURNING id
            """,
            [
                public_number,
                numbering["national_id"],
                numbering["check_digit"],
                numbering["commune_code_at_issue"],
            ],
        )
        beacon_id = cursor.fetchone()[0]

        cursor.execute(
            """
            INSERT INTO public.addresses (
                beacon_id,
                owner_id,
                category,
                name,
                location,
                accuracy_m,
                visibility,
                verification_level,
                access_point_note,
                status,
                commune_id,
                district_id,
                sector_id
            )
            SELECT
                %s,
                %s,
                %s,
                s.place_name,
                s.requested_location,
                s.location_accuracy_m,
                'private',
                'pending',
                s.access_point_note,
                'active',
                s.commune_id,
                s.district_id,
                s.sector_id
            FROM public.order_sites s
            WHERE s.id = %s
            RETURNING id
            """,
            [
                beacon_id,
                customer_id,
                address_category,
                site["id"],
            ],
        )

        address_row = cursor.fetchone()

        if address_row is None:
            raise SalesPaymentFulfillmentError(
                "Création de l'adresse numérique impossible."
            )

        address_id = address_row[0]

        cursor.execute(
            """
            UPDATE public.orders
            SET beacon_id = %s
            WHERE id = %s
            """,
            [beacon_id, order_id],
        )

        cursor.execute(
            """
            UPDATE public.order_sites
            SET beacon_id = %s
            WHERE id = %s
            """,
            [beacon_id, site["id"]],
        )

    return {
        "fulfillment_kind": "digital_address",
        "beacon_id": str(beacon_id),
        "public_number": public_number,
        "address_id": str(address_id),
    }


def _load_physical_preallocation(
    *,
    order_id,
) -> dict[str, Any] | None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                pi.id,
                pi.beacon_id,
                o.beacon_id AS order_beacon_id,
                os.id AS order_site_id,
                os.beacon_id AS site_beacon_id,
                b.public_number,
                a.id AS address_id
            FROM public.pending_installations pi
            JOIN public.orders o
              ON o.id = pi.order_id
            JOIN public.order_sites os
              ON os.order_id = o.id
            LEFT JOIN public.beacons b
              ON b.id = pi.beacon_id
            LEFT JOIN public.addresses a
              ON a.beacon_id = pi.beacon_id
            WHERE pi.order_id = %s
            ORDER BY os.sequence_no
            LIMIT 2
            """,
            [order_id],
        )
        rows = cursor.fetchall()

    if not rows:
        return None

    if len(rows) != 1:
        raise SalesPaymentFulfillmentError(
            "Pré-allocation physique ambiguë : nombre de sites invalide."
        )

    (
        pending_id,
        pending_beacon_id,
        order_beacon_id,
        order_site_id,
        site_beacon_id,
        public_number,
        address_id,
    ) = rows[0]

    links = {
        pending_beacon_id,
        order_beacon_id,
        site_beacon_id,
    }

    if links == {None}:
        return {
            "pending_installation_id": pending_id,
            "order_site_id": order_site_id,
            "beacon_id": None,
            "public_number": None,
            "address_id": None,
        }

    if (
        None in links
        or len(links) != 1
        or public_number is None
        or address_id is None
    ):
        raise SalesPaymentFulfillmentError(
            "Pré-allocation physique existante incohérente."
        )

    return {
        "pending_installation_id": pending_id,
        "order_site_id": order_site_id,
        "beacon_id": pending_beacon_id,
        "public_number": public_number,
        "address_id": address_id,
    }


def _fulfill_physical_installation(
    *,
    order_id,
    order_ref: str,
    customer_id,
    customer_phone: str | None,
    site: dict[str, Any],
    commune_code: str,
    plan_code: str,
) -> dict[str, Any]:
    if site["requested_location"] is None:
        raise SalesPaymentFulfillmentError(
            "La position GPS est obligatoire avant pré-allocation."
        )

    existing = _load_physical_preallocation(
        order_id=order_id
    )

    if existing is not None and existing["beacon_id"] is not None:
        return {
            "fulfillment_kind": "physical_installation",
            "pending_installation_id": str(
                existing["pending_installation_id"]
            ),
            "beacon_id": str(existing["beacon_id"]),
            "public_number": str(existing["public_number"]),
            "address_id": str(existing["address_id"]),
        }

    if site["beacon_id"] is not None:
        raise SalesPaymentFulfillmentError(
            "Le site possède déjà une balise sans pré-allocation canonique."
        )

    beacon_category_by_plan = {
        "residentiel_standard": "residential",
        "residentiel_premium": "residential_plus",
    }

    beacon_category = beacon_category_by_plan.get(
        str(plan_code or "").strip()
    )
    if beacon_category is None:
        from entitlements import ADMIN_GRANT_PLANS

        _granted = ADMIN_GRANT_PLANS.get(str(plan_code or "").strip())
        beacon_category = _granted[1] if _granted else None

    if beacon_category is None:
        raise SalesPaymentFulfillmentError(
            "Plan physique non pris en charge pour la catégorie de balise."
        )

    place_type = str(
        site.get("place_type") or "other"
    ).strip().lower()

    address_category = _ADDRESS_CATEGORY_BY_PLACE_TYPE.get(
        place_type,
        "other",
    )

    numbering = _next_v1_beacon_number(
        commune_code=commune_code
    )
    public_number = numbering["public_number"]

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO public.beacons (
                public_number,
                status,
                category,
                lot_id,
                activated_at,
                national_id,
                check_digit,
                commune_code_at_issue,
                numbering_version
            )
            VALUES (
                %s,
                'available',
                %s,
                NULL,
                NULL,
                %s,
                %s,
                %s,
                'v1'
            )
            RETURNING id
            """,
            [
                public_number,
                beacon_category,
                numbering["national_id"],
                numbering["check_digit"],
                numbering["commune_code_at_issue"],
            ],
        )
        beacon_id = cursor.fetchone()[0]

        cursor.execute(
            """
            INSERT INTO public.addresses (
                beacon_id,
                owner_id,
                category,
                name,
                location,
                accuracy_m,
                visibility,
                verification_level,
                access_point_note,
                status,
                commune_id,
                district_id,
                sector_id
            )
            SELECT
                %s,
                %s,
                %s,
                s.place_name,
                s.requested_location,
                s.location_accuracy_m,
                'private',
                'pending',
                s.access_point_note,
                'active',
                s.commune_id,
                s.district_id,
                s.sector_id
            FROM public.order_sites s
            WHERE s.id = %s
            RETURNING id
            """,
            [
                beacon_id,
                customer_id,
                address_category,
                site["id"],
            ],
        )

        address_row = cursor.fetchone()

        if address_row is None:
            raise SalesPaymentFulfillmentError(
                "Création de l'adresse physique pré-allouée impossible."
            )

        address_id = address_row[0]

        cursor.execute(
            """
            UPDATE public.orders
            SET beacon_id = %s
            WHERE id = %s
              AND beacon_id IS NULL
            """,
            [beacon_id, order_id],
        )
        if cursor.rowcount != 1:
            raise SalesPaymentFulfillmentError(
                "La commande a été pré-allouée concurremment."
            )

        cursor.execute(
            """
            UPDATE public.order_sites
            SET beacon_id = %s
            WHERE id = %s
              AND beacon_id IS NULL
            """,
            [beacon_id, site["id"]],
        )
        if cursor.rowcount != 1:
            raise SalesPaymentFulfillmentError(
                "Le site a été pré-alloué concurremment."
            )

        if existing is None:
            cursor.execute(
                """
                INSERT INTO public.pending_installations (
                    beacon_id,
                    order_id,
                    customer_id,
                    phone,
                    note,
                    status
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    'pending'
                )
                RETURNING id
                """,
                [
                    beacon_id,
                    order_id,
                    customer_id,
                    customer_phone,
                    (
                        "Installation Adresse GN à planifier — "
                        f"commande {order_ref}"
                    ),
                ],
            )
            pending_id = cursor.fetchone()[0]
        else:
            pending_id = existing["pending_installation_id"]
            cursor.execute(
                """
                UPDATE public.pending_installations
                SET
                    beacon_id = %s,
                    updated_at = NOW()
                WHERE id = %s
                  AND beacon_id IS NULL
                  AND status = 'pending'
                """,
                [beacon_id, pending_id],
            )
            if cursor.rowcount != 1:
                raise SalesPaymentFulfillmentError(
                    "La demande d'installation a été pré-allouée concurremment."
                )

    return {
        "fulfillment_kind": "physical_installation",
        "pending_installation_id": str(pending_id),
        "beacon_id": str(beacon_id),
        "public_number": public_number,
        "address_id": str(address_id),
    }


@transaction.atomic
def confirm_manual_payment_core(
    *,
    actor_id: str,
    payment_id: str,
    external_ref: str,
    note: str | None = None,
) -> dict[str, Any]:
    clean_external_ref = str(
        external_ref
        or ""
    ).strip()

    clean_note = (
        str(note).strip()
        if note is not None
        else None
    )

    if not clean_external_ref:
        raise SalesPaymentConfirmStateError(
            "Référence de règlement obligatoire."
        )

    if len(clean_external_ref) > 200:
        raise SalesPaymentConfirmStateError(
            "Référence de règlement trop longue."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                p.id,
                p.order_id,
                p.provider,
                p.status AS payment_status,
                p.amount_gnf AS payment_amount_gnf,
                p.external_ref,
                o.order_ref,
                o.customer_id,
                o.status AS order_status,
                o.amount_gnf AS order_amount_gnf,
                o.items,
                o.devis_demande,
                o.beacon_id,
                o.phone AS order_phone,
                pr.phone AS profile_phone
            FROM public.payments p
            JOIN public.orders o
              ON o.id = p.order_id
            LEFT JOIN public.profiles pr
              ON pr.id = o.customer_id
            WHERE p.id = %s
            FOR UPDATE OF p, o
            """,
            [payment_id],
        )

        row = _dict_one(cursor)

    if row is None:
        raise SalesPaymentNotFoundError(
            "Paiement introuvable."
        )

    if row["provider"] != "manual":
        raise SalesPaymentConfirmStateError(
            "Seuls les paiements manuels sont confirmables dans 15G2B8."
        )

    payment_contract = (
        _payment_order_contract_from_items(
            items=row["items"],
        )
    )

    fulfillment_kind = (
        payment_contract[
            "fulfillment_kind"
        ]
    )

    plan_code = (
        payment_contract[
            "plan_code"
        ]
    )

    if row["payment_status"] == "success":
        if row["order_status"] != "paid":
            raise SalesPaymentConfirmStateError(
                "Paiement confirmé mais commande non payée : état incohérent."
            )

        existing_fulfillment = _load_confirmation_result(
            order_id=str(row["order_id"]),
            fulfillment_kind=fulfillment_kind,
        )

        generic_installation = None

        if (
            fulfillment_kind
            == "physical_installation"
        ):
            if (
                existing_fulfillment[
                    "pending_installation_status"
                ]
                == "pending"
            ):
                generic_installation = (
                    ensure_customer_order_installation_request(
                        actor_id=actor_id,
                        order_id=str(
                            row["order_id"]
                        ),
                        legacy_pending_installation_id=(
                            existing_fulfillment[
                                "pending_installation_id"
                            ]
                        ),
                        legacy_beacon_id=(
                            existing_fulfillment[
                                "beacon_id"
                            ]
                        ),
                    )
                )
            else:
                generic_installation = {
                    "ok": True,
                    "idempotent": True,
                    "skipped": True,
                    "reason": (
                        "legacy_installation_not_pending"
                    ),
                    "legacy_status": (
                        existing_fulfillment[
                            "pending_installation_status"
                        ]
                    ),
                }

        return {
            "ok": True,
            "idempotent": True,
            "payment_id": str(row["id"]),
            "order_ref": str(row["order_ref"]),
            "external_ref": row["external_ref"],
            "fulfillment": existing_fulfillment,
            "generic_installation": generic_installation,
        }

    if row["payment_status"] != "pending":
        raise SalesPaymentConfirmStateError(
            "Ce paiement n'est plus en attente."
        )

    if row["customer_id"] is None:
        raise SalesPaymentFulfillmentError(
            "Commande sans customer_id : confirmation interdite."
        )

    if row["order_status"] != "pending":
        raise SalesPaymentConfirmStateError(
            "La commande n'est plus en attente."
        )

    if bool(row["devis_demande"]):
        raise SalesPaymentFulfillmentError(
            "Une commande sur devis ne peut pas être confirmée ici."
        )

    payment_amount = int(
        row["payment_amount_gnf"]
        or 0
    )

    order_amount = int(
        row["order_amount_gnf"]
        or 0
    )

    if (
        payment_amount <= 0
        or order_amount <= 0
        or payment_amount != order_amount
    ):
        raise SalesPaymentConfirmStateError(
            "Le montant du paiement ne correspond pas à la commande."
        )

    if (
        fulfillment_kind
        == "physical_installation"
    ):
        _require_physical_installation_v1(
            items=row["items"],
        )

    site = _lock_single_order_site(
        order_id=str(row["order_id"])
    )

    if site["requested_location"] is None:
        raise SalesPaymentFulfillmentError(
            "La position GPS est obligatoire avant confirmation."
        )

    commune = _resolve_site_commune(
        commune_id=site["commune_id"]
    )

    if fulfillment_kind == "digital_address":
        if row["beacon_id"] is not None:
            raise SalesPaymentFulfillmentError(
                "La commande possède déjà une balise."
            )

        fulfillment = _fulfill_digital_address(
            order_id=row["order_id"],
            order_ref=str(row["order_ref"]),
            customer_id=row["customer_id"],
            site=site,
            commune_code=str(
                commune["commune_code"]
            ),
        )

    else:
        fulfillment = _fulfill_physical_installation(
            order_id=row["order_id"],
            order_ref=str(row["order_ref"]),
            customer_id=row["customer_id"],
            customer_phone=(
                row["profile_phone"]
                or row["order_phone"]
            ),
            site=site,
            commune_code=str(
                commune["commune_code"]
            ),
            plan_code=plan_code,
        )

    generic_installation = None

    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.payments
            SET
                status = 'success',
                external_ref = %s,
                confirmed_by = %s,
                confirmed_at = NOW(),
                paid_at = NOW()
            WHERE id = %s
            """,
            [
                clean_external_ref,
                actor_id,
                row["id"],
            ],
        )

        cursor.execute(
            """
            UPDATE public.orders
            SET
                status = 'paid',
                notes = CASE
                    WHEN %s IS NULL OR %s = ''
                    THEN notes
                    ELSE %s
                END
            WHERE id = %s
            """,
            [
                clean_note,
                clean_note,
                clean_note,
                row["order_id"],
            ],
        )

        if (
            fulfillment_kind
            == "physical_installation"
        ):
            generic_installation = (
                ensure_customer_order_installation_request(
                    actor_id=actor_id,
                    order_id=str(
                        row["order_id"]
                    ),
                    legacy_pending_installation_id=(
                        fulfillment[
                            "pending_installation_id"
                        ]
                    ),
                    legacy_beacon_id=(
                        fulfillment[
                            "beacon_id"
                        ]
                    ),
                )
            )

        cursor.execute(
            """
            INSERT INTO public.notifications (
                user_id,
                type,
                payload
            )
            VALUES (
                %s,
                'payment_confirmed',
                jsonb_build_object(
                    'order_ref',
                    %s,
                    'fulfillment_kind',
                    %s,
                    'message',
                    %s
                )
            )
            RETURNING id
            """,
            [
                row["customer_id"],
                row["order_ref"],
                fulfillment_kind,
                (
                    "Votre paiement a été confirmé. "
                    "Le traitement de votre commande Adresse GN est en cours."
                ),
            ],
        )

        notification_id = cursor.fetchone()[0]

        cursor.execute(
            """
            INSERT INTO public.audit_logs (
                actor_id,
                action,
                entity,
                entity_id,
                after
            )
            VALUES (
                %s,
                'payment.confirm.core',
                'payments',
                %s,
                jsonb_build_object(
                    'order_ref',
                    %s,
                    'external_ref',
                    %s,
                    'fulfillment_kind',
                    %s,
                    'fulfillment',
                    %s::jsonb
                )
            )
            RETURNING id
            """,
            [
                actor_id,
                row["id"],
                row["order_ref"],
                clean_external_ref,
                fulfillment_kind,
                __import__("json").dumps(
                    fulfillment
                ),
            ],
        )

        audit_id = cursor.fetchone()[0]

    return {
        "ok": True,
        "idempotent": False,
        "payment_id": str(row["id"]),
        "order_ref": str(row["order_ref"]),
        "external_ref": clean_external_ref,
        "fulfillment": fulfillment,
        "generic_installation": generic_installation,
        "notification_id": str(notification_id),
        "audit_id": str(audit_id),
    }


# ============================================================
# PHASE 15G2B11 — manual confirmation + invoice orchestration
# ============================================================

class ManualPaymentInvoiceOrchestrationError(RuntimeError):
    pass


def _confirmed_manual_payment_order_id(
    *,
    payment_id: str,
) -> str:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                p.order_id,
                p.provider,
                p.status,
                o.status
            FROM public.payments p
            JOIN public.orders o
              ON o.id = p.order_id
            WHERE p.id = %s
            LIMIT 1
            """,
            [payment_id],
        )

        row = cursor.fetchone()

    if row is None:
        raise ManualPaymentInvoiceOrchestrationError(
            "Paiement introuvable après confirmation."
        )

    order_id, provider, payment_status, order_status = row

    if str(provider) != "manual":
        raise ManualPaymentInvoiceOrchestrationError(
            "Le paiement confirmé n'est pas manuel."
        )

    if (
        str(payment_status) != "success"
        or str(order_status) != "paid"
    ):
        raise ManualPaymentInvoiceOrchestrationError(
            "Etat paiement/commande incohérent après confirmation."
        )

    return str(order_id)


def confirm_manual_payment_with_invoice(
    *,
    actor_id: str,
    payment_id: str,
    external_ref: str,
    note: str | None = None,
) -> dict:
    """
    Orchestration de production non exposée publiquement.

    Ordre volontaire :
    1) garde identité légale,
    2) confirmation + fulfillment B8,
    3) facture DB B9E,
    4) publication PDF/Storage B9E.

    Une erreur de publication Storage ne remet jamais en cause
    le paiement déjà confirmé ni le fulfillment déjà réalisé.
    Le même appel peut être rejoué : B8, la facture DB et la
    publication sont idempotents.
    """
    from .invoices import (
        prepare_paid_invoice_record,
        publish_invoice_pdf,
        require_invoice_legal_identity,
    )

    # Important : bloquer AVANT de confirmer le paiement si
    # l'identité légale n'est pas configurée.
    require_invoice_legal_identity()

    confirmation = confirm_manual_payment_core(
        actor_id=actor_id,
        payment_id=payment_id,
        external_ref=external_ref,
        note=note,
    )

    order_id = _confirmed_manual_payment_order_id(
        payment_id=payment_id
    )

    try:
        invoice = prepare_paid_invoice_record(
            order_id=order_id
        )
    except RuntimeError as exc:
        return {
            "ok": True,
            "payment_confirmed": True,
            "order_id": order_id,
            "confirmation": confirmation,
            "invoice_state": "db_pending_retry",
            "invoice": None,
            "publication": None,
            "invoice_error": str(exc)[:500],
        }

    try:
        publication = publish_invoice_pdf(
            invoice_id=invoice["id"]
        )
    except RuntimeError as exc:
        return {
            "ok": True,
            "payment_confirmed": True,
            "order_id": order_id,
            "confirmation": confirmation,
            "invoice_state": "storage_pending_retry",
            "invoice": invoice,
            "publication": None,
            "invoice_error": str(exc)[:500],
        }

    return {
        "ok": True,
        "payment_confirmed": True,
        "order_id": order_id,
        "confirmation": confirmation,
        "invoice_state": "published",
        "invoice": invoice,
        "publication": publication,
        "invoice_error": None,
    }

# ============================================================
# SALES-PRO-V8 ? order-level manual Sales confirmation
# ============================================================

@transaction.atomic
def ensure_sales_manual_payment_for_order(
    *,
    order_ref: str,
) -> dict[str, Any]:
    """
    Pr?pare un paiement manuel pending pour une commande
    commerciale historique ou cr??e sans payment intent.
    """
    clean_order_ref = str(
        order_ref
        or ""
    ).strip()

    if not clean_order_ref:
        raise PaymentOrderNotFoundError(
            "Commande introuvable."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                o.id,
                o.order_ref,
                o.customer_id,
                o.amount_gnf,
                o.status,
                o.payment_method,
                o.devis_demande
            FROM public.orders o
            WHERE o.order_ref = %s
            LIMIT 1
            FOR UPDATE
            """,
            [clean_order_ref],
        )

        order = _dict_one(
            cursor
        )

        if order is None:
            raise PaymentOrderNotFoundError(
                "Commande introuvable."
            )

        if str(
            order["status"]
            or ""
        ) != "pending":
            raise SalesPaymentConfirmStateError(
                "La commande n'est plus en attente."
            )

        if str(
            order["payment_method"]
            or ""
        ) != "manual":
            raise SalesPaymentConfirmStateError(
                "Cette commande n'utilise pas un paiement manuel."
            )

        if bool(
            order["devis_demande"]
        ):
            raise SalesPaymentConfirmStateError(
                "Une demande de devis ne peut pas ?tre valid?e comme un paiement."
            )

        if order["customer_id"] is None:
            raise SalesPaymentFulfillmentError(
                "La commande n'est pas rattach?e ? un client."
            )

        amount_gnf = int(
            order["amount_gnf"]
            or 0
        )

        if amount_gnf <= 0:
            raise SalesPaymentConfirmStateError(
                "Le montant de la commande est invalide."
            )

        cursor.execute(
            """
            SELECT
                p.id,
                p.status,
                p.amount_gnf,
                p.external_ref,
                p.created_at
            FROM public.payments p
            WHERE
                p.order_id = %s
                AND p.provider = 'manual'
                AND p.status = 'pending'
            ORDER BY
                p.created_at DESC,
                p.id DESC
            LIMIT 1
            FOR UPDATE
            """,
            [order["id"]],
        )

        payment = _dict_one(
            cursor
        )

        created = False

        if payment is None:
            cursor.execute(
                """
                SELECT
                    p.id
                FROM public.payments p
                WHERE
                    p.order_id = %s
                    AND p.provider = 'manual'
                    AND p.status = 'success'
                ORDER BY
                    p.created_at DESC,
                    p.id DESC
                LIMIT 1
                """,
                [order["id"]],
            )

            successful_payment = (
                cursor.fetchone()
            )

            if successful_payment is not None:
                raise SalesPaymentConfirmStateError(
                    "Cette commande poss?de d?j? un paiement confirm?."
                )

            intent_id = (
                f"sales_manual_{clean_order_ref}_"
                f"{uuid4().hex[:12]}"
            )

            cursor.execute(
                """
                INSERT INTO public.payments (
                    order_id,
                    provider,
                    amount_gnf,
                    status,
                    intent_id
                )
                VALUES (
                    %s,
                    'manual',
                    %s,
                    'pending',
                    %s
                )
                RETURNING
                    id,
                    status,
                    amount_gnf,
                    external_ref,
                    created_at
                """,
                [
                    order["id"],
                    amount_gnf,
                    intent_id,
                ],
            )

            payment = _dict_one(
                cursor
            )

            created = True

    if payment is None:
        raise SalesPaymentConfirmError(
            "Impossible de pr?parer le paiement manuel."
        )

    if int(
        payment["amount_gnf"]
        or 0
    ) != amount_gnf:
        raise SalesPaymentConfirmStateError(
            "Le montant du paiement ne correspond pas ? la commande."
        )

    return {
        "payment_id": str(
            payment["id"]
        ),
        "order_id": str(
            order["id"]
        ),
        "order_ref": str(
            order["order_ref"]
        ),
        "created": created,
    }


def confirm_sales_order_manual_payment_with_invoice(
    *,
    actor_id: str,
    order_ref: str,
    external_ref: str,
    note: str | None = None,
) -> dict:
    prepared = (
        ensure_sales_manual_payment_for_order(
            order_ref=order_ref,
        )
    )

    result = (
        confirm_manual_payment_with_invoice(
            actor_id=actor_id,
            payment_id=prepared[
                "payment_id"
            ],
            external_ref=external_ref,
            note=note,
        )
    )

    return {
        **result,
        "order_ref": prepared[
            "order_ref"
        ],
        "payment_id": prepared[
            "payment_id"
        ],
        "payment_created_for_confirmation": (
            prepared[
                "created"
            ]
        ),
    }
