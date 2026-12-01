"""Lecture / ecriture de la fiche d'un lieu (table public.establishments, 1 fiche par adresse)."""
from __future__ import annotations

import json
from typing import Any

from entitlements import effective_address_capabilities

from .establishment_rules import ALL_FIELDS

_COLUMNS = (
    "id::text, business_name, phone, opening_hours, description, cover_url, "
    "whatsapp, email, website, languages, payment_methods, amenities, price_range, rating_avg, rating_count, "
    "check_in, check_out"
)


def _row_to_dict(row) -> dict[str, Any]:
    hours = row[3]
    if isinstance(hours, str):
        try:
            hours = json.loads(hours)
        except (ValueError, TypeError):
            hours = None
    return {
        "id": row[0], "business_name": row[1], "phone": row[2],
        "opening_hours": hours if isinstance(hours, dict) else None,
        "description": row[4], "cover_url": row[5],
        "whatsapp": row[6], "email": row[7], "website": row[8],
        "languages": list(row[9] or []), "payment_methods": list(row[10] or []),
        "amenities": list(row[11] or []), "price_range": row[12],
        "rating_avg": float(row[13]) if row[13] is not None else None,
        "rating_count": int(row[14] or 0),
        "check_in": row[15], "check_out": row[16],
    }


def fetch_establishment(cursor, address_id: str) -> dict[str, Any] | None:
    cursor.execute(f"SELECT {_COLUMNS} FROM public.establishments WHERE address_id = %s", [address_id])
    row = cursor.fetchone()
    return _row_to_dict(row) if row else None


def fetch_address_kind(cursor, address_id: str, *, for_update: bool = False) -> dict[str, Any] | None:
    cursor.execute(
        "SELECT status, category, visibility FROM public.addresses WHERE id = %s" + (" FOR UPDATE" if for_update else ""),
        [address_id],
    )
    row = cursor.fetchone()
    return {"status": row[0], "category": row[1], "visibility": row[2]} if row else None


def save_establishment(cursor, address_id: str, fields: dict[str, Any]) -> tuple[dict | None, dict]:
    """Cree ou met a jour la fiche. Ne touche que les champs fournis. Retourne (avant, apres)."""
    unknown = set(fields) - ALL_FIELDS
    if unknown:
        raise ValueError(f"Champ inconnu : {sorted(unknown)[0]}")
    before = fetch_establishment(cursor, address_id)

    def value(name: str):
        v = fields[name]
        return json.dumps(v) if name == "opening_hours" and v is not None else v

    if before is None:
        cols = ["address_id", *fields.keys()]
        marks = ["%s", *("%s::jsonb" if c == "opening_hours" else "%s" for c in fields)]
        cursor.execute(
            f"INSERT INTO public.establishments ({', '.join(cols)}) VALUES ({', '.join(marks)})",
            [address_id, *(value(c) for c in fields)],
        )
    else:
        sets = [f"{c} = {'%s::jsonb' if c == 'opening_hours' else '%s'}" for c in fields]
        cursor.execute(
            f"UPDATE public.establishments SET {', '.join(sets)} WHERE address_id = %s",
            [*(value(c) for c in fields), address_id],
        )
    after = fetch_establishment(cursor, address_id)
    assert after is not None
    return before, after


def insert_audit(cursor, *, actor_id: str, action: str, entity_id: str, before: Any, after: Any, entity: str = 'establishment') -> None:
    cursor.execute(
        "INSERT INTO public.audit_logs (actor_id, action, entity, entity_id, before, after) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb)",
        [actor_id, action, entity, entity_id,
         json.dumps(before) if before is not None else None,
         json.dumps(after) if after is not None else None],
    )

def resolve_address_capabilities(cursor, address_id: str) -> list[str]:
    """Droits effectifs d'une adresse : instantane de la derniere commande payee liee a sa balise
    (meme regle que le portail proprietaire)."""
    cursor.execute(
        """
        SELECT a.status, o.id, o.items
        FROM public.addresses a
        LEFT JOIN LATERAL (
            SELECT ord.id, ord.items
            FROM public.orders ord
            WHERE ord.customer_id = a.owner_id
              AND ord.beacon_id = a.beacon_id
              AND ord.status = 'paid'
            ORDER BY ord.created_at DESC
            LIMIT 1
        ) o ON TRUE
        WHERE a.id = %s
        LIMIT 1
        """,
        [address_id],
    )
    row = cursor.fetchone()
    if row is None:
        return []
    return effective_address_capabilities(
        address_status=str(row[0]),
        has_paid_order=row[1] is not None,
        order_items=row[2],
    )
