"""Fiche enrichie d'un lieu : lecture publique, tarifs, photos, avis. Acces base en SQL brut (role postgres)."""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote
from uuid import uuid4

from django.conf import settings

from .establishment_rules import EstablishmentValidationError
from .establishments import fetch_establishment
from .fiche_rules import MAX_OFFERS, MAX_PHOTOS, short_name

BUCKET = "establishment-media"
_OFFER_COLS = "id::text, kind, label, description, price_amount, price_unit, currency, capacity, sort_order, is_active, amenities"


def public_photo_url(path: str) -> str:
    return f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/public/{BUCKET}/{quote(path, safe='/')}"


def resolve_public_address(cursor, number: str) -> dict[str, Any] | None:
    """Adresse publique active, non-habitation, ayant une fiche. None sinon."""
    cursor.execute(
        """
        SELECT a.id::text, a.category, e.id::text
        FROM public.beacons b
        JOIN public.addresses a ON a.beacon_id = b.id
        JOIN public.establishments e ON e.address_id = a.id
        WHERE b.public_number = %s AND a.visibility = 'public' AND a.status = 'active' AND a.category <> 'habitation'
        LIMIT 1
        """,
        [number],
    )
    row = cursor.fetchone()
    return {"address_id": row[0], "category": row[1], "establishment_id": row[2]} if row else None


def _offer(row) -> dict[str, Any]:
    return {
        "id": row[0], "kind": row[1], "label": row[2], "description": row[3], "price_amount": row[4],
        "price_unit": row[5], "currency": row[6], "capacity": row[7], "sort_order": row[8], "is_active": row[9],
        "amenities": list(row[10] or []),
    }


def list_offers(cursor, establishment_id: str, *, include_inactive: bool = False) -> list[dict[str, Any]]:
    cursor.execute(
        f"SELECT {_OFFER_COLS} FROM public.establishment_offers WHERE establishment_id = %s"
        + ("" if include_inactive else " AND is_active")
        + " ORDER BY sort_order, created_at",
        [establishment_id],
    )
    return [_offer(r) for r in cursor.fetchall()]


def list_photos(cursor, establishment_id: str) -> list[dict[str, Any]]:
    cursor.execute(
        'SELECT id::text, url, caption, offer_id::text, "order", storage_path FROM public.establishment_photos '
        'WHERE establishment_id = %s ORDER BY "order", id',
        [establishment_id],
    )
    return [
        {"id": r[0], "url": r[1], "caption": r[2], "offer_id": r[3], "sort_order": r[4], "managed": bool(r[5])}
        for r in cursor.fetchall()
    ]


def rating_summary(cursor, establishment_id: str) -> dict[str, Any]:
    cursor.execute(
        "SELECT rating, count(*) FROM public.establishment_reviews "
        "WHERE establishment_id = %s AND status = 'published' GROUP BY rating",
        [establishment_id],
    )
    hist = {str(i): 0 for i in range(1, 6)}
    for rating, count in cursor.fetchall():
        hist[str(rating)] = int(count)
    total = sum(hist.values())
    avg = round(sum(int(k) * v for k, v in hist.items()) / total, 1) if total else None
    return {"average": avg, "count": total, "histogram": hist}


def list_reviews(cursor, establishment_id: str, *, viewer_id: str | None = None, limit: int = 20,
                 include_hidden: bool = False) -> list[dict[str, Any]]:
    cursor.execute(
        """
        SELECT r.id::text, r.rating, r.comment, r.created_at, r.updated_at, p.full_name, r.user_id::text,
               r.status, r.hidden_reason, r.owner_reply, r.owner_reply_at
        FROM public.establishment_reviews r
        LEFT JOIN public.profiles p ON p.id = r.user_id
        WHERE r.establishment_id = %s AND (%s OR r.status = 'published')
        ORDER BY r.created_at DESC
        LIMIT %s
        """,
        [establishment_id, include_hidden, limit],
    )
    out = []
    for r in cursor.fetchall():
        item = {
            "id": r[0], "rating": r[1], "comment": r[2], "created_at": r[3].isoformat(),
            "edited": r[4] > r[3], "author": short_name(r[5]),
            "mine": bool(viewer_id and r[6] == viewer_id),
            "owner_reply": r[9],
            "owner_reply_at": r[10].isoformat() if r[10] else None,
        }
        if include_hidden:
            item.update({"status": r[7], "hidden_reason": r[8]})
        out.append(item)
    return out


def my_review(cursor, establishment_id: str, user_id: str) -> dict[str, Any] | None:
    cursor.execute(
        "SELECT id::text, rating, comment, status FROM public.establishment_reviews "
        "WHERE establishment_id = %s AND user_id = %s",
        [establishment_id, user_id],
    )
    r = cursor.fetchone()
    return {"id": r[0], "rating": r[1], "comment": r[2], "status": r[3]} if r else None


def is_verified(cursor, address_id: str) -> bool:
    """Badge « Etablissement verifie » : le forfait en cours porte la capacite VERIFIED_BADGE."""
    from entitlements import VERIFIED_BADGE
    from .establishments import resolve_address_capabilities
    return VERIFIED_BADGE in resolve_address_capabilities(cursor, address_id)


def set_owner_reply(cursor, establishment_id: str, review_id: str, reply: str | None) -> bool:
    cursor.execute(
        "UPDATE public.establishment_reviews SET owner_reply = %s, "
        "owner_reply_at = CASE WHEN %s IS NULL THEN NULL ELSE now() END, updated_at = updated_at "
        "WHERE id = %s AND establishment_id = %s AND status = 'published'",
        [reply, reply, review_id, establishment_id],
    )
    return cursor.rowcount == 1


def public_fiche(cursor, resolved: dict[str, Any], viewer_id: str | None) -> dict[str, Any]:
    est = fetch_establishment(cursor, resolved["address_id"]) or {}
    eid = resolved["establishment_id"]
    est.pop("id", None)
    return {
        "category": resolved["category"],
        "verified": is_verified(cursor, resolved["address_id"]),
        "establishment": est,
        "offers": list_offers(cursor, eid),
        "photos": list_photos(cursor, eid),
        "rating": rating_summary(cursor, eid),
        "reviews": list_reviews(cursor, eid, viewer_id=viewer_id),
        "my_review": my_review(cursor, eid, viewer_id) if viewer_id else None,
    }


# --- Tarifs ---------------------------------------------------------------

def create_offer(cursor, establishment_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    cursor.execute("SELECT count(*) FROM public.establishment_offers WHERE establishment_id = %s", [establishment_id])
    if cursor.fetchone()[0] >= MAX_OFFERS:
        raise EstablishmentValidationError("label", f"Maximum {MAX_OFFERS} types par lieu.")
    cols = ["establishment_id", *fields]
    cursor.execute(
        f"INSERT INTO public.establishment_offers ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
        f"RETURNING {_OFFER_COLS}",
        [establishment_id, *fields.values()],
    )
    return _offer(cursor.fetchone())


def update_offer(cursor, establishment_id: str, offer_id: str, fields: dict[str, Any]) -> tuple[dict | None, dict | None]:
    cursor.execute(
        f"SELECT {_OFFER_COLS} FROM public.establishment_offers WHERE id = %s AND establishment_id = %s FOR UPDATE",
        [offer_id, establishment_id],
    )
    row = cursor.fetchone()
    if not row:
        return None, None
    sets = [f"{c} = %s" for c in fields] + ["updated_at = now()"]
    cursor.execute(
        f"UPDATE public.establishment_offers SET {', '.join(sets)} WHERE id = %s RETURNING {_OFFER_COLS}",
        [*fields.values(), offer_id],
    )
    return _offer(row), _offer(cursor.fetchone())


def delete_offer(cursor, establishment_id: str, offer_id: str) -> dict | None:
    cursor.execute(
        f"DELETE FROM public.establishment_offers WHERE id = %s AND establishment_id = %s RETURNING {_OFFER_COLS}",
        [offer_id, establishment_id],
    )
    row = cursor.fetchone()
    return _offer(row) if row else None


# --- Photos ---------------------------------------------------------------

def count_photos(cursor, establishment_id: str) -> int:
    cursor.execute("SELECT count(*) FROM public.establishment_photos WHERE establishment_id = %s", [establishment_id])
    return int(cursor.fetchone()[0])


def new_photo_path(establishment_id: str, ext: str) -> str:
    return f"{establishment_id}/{uuid4().hex}{ext}"


def storage_upload(path: str, data: bytes, content_type: str) -> None:
    from .claims import _storage_request  # meme client Storage que les justificatifs
    url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{BUCKET}/{quote(path, safe='/')}"
    _storage_request("POST", url, body=data, content_type=content_type)


def storage_delete(path: str) -> None:
    from .claims import _storage_request
    url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{BUCKET}/{quote(path, safe='/')}"
    try:
        _storage_request("DELETE", url)
    except Exception:  # un fichier orphelin ne doit pas bloquer la suppression de la photo
        pass


def add_photo(cursor, establishment_id: str, *, path: str, caption: str | None, offer_id: str | None) -> dict[str, Any]:
    cursor.execute(
        'SELECT coalesce(max("order"), 0) + 1 FROM public.establishment_photos WHERE establishment_id = %s',
        [establishment_id],
    )
    order = cursor.fetchone()[0]
    if offer_id:
        cursor.execute("SELECT 1 FROM public.establishment_offers WHERE id = %s AND establishment_id = %s",
                       [offer_id, establishment_id])
        if not cursor.fetchone():
            raise EstablishmentValidationError("offer_id", "Type de chambre introuvable.")
    cursor.execute(
        'INSERT INTO public.establishment_photos (establishment_id, url, caption, offer_id, "order", storage_path) '
        "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id::text",
        [establishment_id, public_photo_url(path), caption, offer_id, order, path],
    )
    return {"id": cursor.fetchone()[0], "url": public_photo_url(path), "caption": caption, "offer_id": offer_id,
            "sort_order": order, "managed": True}


def update_photo(cursor, establishment_id: str, photo_id: str, fields: dict[str, Any]) -> bool:
    mapping = {"caption": "caption", "offer_id": "offer_id", "sort_order": '"order"'}
    if fields.get("offer_id"):
        cursor.execute("SELECT 1 FROM public.establishment_offers WHERE id = %s AND establishment_id = %s",
                       [fields["offer_id"], establishment_id])
        if not cursor.fetchone():
            raise EstablishmentValidationError("offer_id", "Type de chambre introuvable.")
    sets = [f"{mapping[c]} = %s" for c in fields]
    cursor.execute(
        f"UPDATE public.establishment_photos SET {', '.join(sets)} WHERE id = %s AND establishment_id = %s",
        [*fields.values(), photo_id, establishment_id],
    )
    return cursor.rowcount == 1


def delete_photo(cursor, establishment_id: str, photo_id: str) -> str | None | bool:
    """Retourne le chemin Storage (ou '' si photo non geree), False si introuvable."""
    cursor.execute(
        "DELETE FROM public.establishment_photos WHERE id = %s AND establishment_id = %s RETURNING storage_path",
        [photo_id, establishment_id],
    )
    row = cursor.fetchone()
    return False if not row else (row[0] or "")


# --- Avis -----------------------------------------------------------------

def upsert_review(cursor, establishment_id: str, user_id: str, rating: int, comment: str | None) -> dict[str, Any]:
    cursor.execute(
        """
        INSERT INTO public.establishment_reviews (establishment_id, user_id, rating, comment)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (establishment_id, user_id)
        DO UPDATE SET rating = EXCLUDED.rating, comment = EXCLUDED.comment, updated_at = now()
        RETURNING id::text, status
        """,
        [establishment_id, user_id, rating, comment],
    )
    rid, status = cursor.fetchone()
    return {"id": rid, "rating": rating, "comment": comment, "status": status}


REVIEWS_PER_DAY = 20


def is_address_owner(cursor, address_id: str, user_id: str) -> bool:
    cursor.execute("SELECT 1 FROM public.addresses WHERE id = %s AND owner_id = %s", [address_id, user_id])
    return cursor.fetchone() is not None


def reviews_written_today(cursor, user_id: str) -> int:
    cursor.execute(
        "SELECT count(*) FROM public.establishment_reviews WHERE user_id = %s AND updated_at >= now() - interval '24 hours'",
        [user_id],
    )
    return int(cursor.fetchone()[0])


def delete_my_review(cursor, establishment_id: str, user_id: str) -> bool:
    cursor.execute("DELETE FROM public.establishment_reviews WHERE establishment_id = %s AND user_id = %s",
                   [establishment_id, user_id])
    return cursor.rowcount == 1


def report_review(cursor, review_id: str, reporter_id: str, reason: str | None) -> bool:
    cursor.execute("SELECT 1 FROM public.establishment_reviews WHERE id = %s AND status = 'published'", [review_id])
    if not cursor.fetchone():
        return False
    cursor.execute(
        "INSERT INTO public.establishment_review_reports (review_id, reporter_id, reason) VALUES (%s, %s, %s) "
        "ON CONFLICT (review_id, reporter_id) DO NOTHING",
        [review_id, reporter_id, (reason or "").strip()[:500] or None],
    )
    return True


def set_review_status(cursor, review_id: str, status: str, reason: str | None) -> dict | None:
    cursor.execute(
        "UPDATE public.establishment_reviews SET status = %s, hidden_reason = %s, updated_at = updated_at "
        "WHERE id = %s RETURNING establishment_id::text, rating, comment, status",
        [status, (reason or None) if status == "hidden" else None, review_id],
    )
    row = cursor.fetchone()
    return {"establishment_id": row[0], "rating": row[1], "comment": row[2], "status": row[3]} if row else None


def audit_json(value: Any) -> Any:
    return json.loads(json.dumps(value, default=str)) if value is not None else None
