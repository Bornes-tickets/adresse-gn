"""Regles de validation de la fiche enrichie (tarifs, photos, avis, contacts, equipements).
Module pur : aucun acces base, aucun import Django."""
from __future__ import annotations

import re
from typing import Any

from .establishment_rules import EstablishmentValidationError as ValidationError

OFFER_KINDS = ("room", "service")
AMENITIES = (
    "wifi", "climatisation", "parking", "restaurant", "piscine", "groupe_electrogene",
    "eau_chaude", "petit_dejeuner", "salle_de_sport", "navette", "securite_24h", "accessible_pmr",
    "livraison", "a_emporter", "terrasse", "tv", "salle_reunion", "ascenseur",
)
PAYMENT_METHODS = ("especes", "orange_money", "mtn_momo", "carte_bancaire", "virement")
LANGUAGES = ("fr", "en", "ar", "pular", "malinke", "soussou")
ROOM_COMFORTS = (
    "lit_king", "lit_double", "lits_jumeaux", "climatisation", "ventilateur", "wifi", "tv", "minibar", "coffre_fort",
    "salle_de_bain_privee", "douche", "baignoire", "eau_chaude", "balcon", "vue_mer", "bureau", "moustiquaire",
    "telephone", "seche_cheveux", "fer_repasser", "petit_dejeuner", "service_chambre", "salon", "kitchenette",
)
PHOTO_MAX_BYTES = 5 * 1024 * 1024
PHOTO_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_PHOTOS = 30
MAX_OFFERS = 40

CONTACT_FIELDS = frozenset({"whatsapp", "email", "website", "languages", "payment_methods", "price_range", "check_in", "check_out"})
RICH_FIELDS = frozenset({"amenities"})


def _text(value: Any, field: str, max_len: int, *, required: bool = False, min_len: int = 0) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValidationError(field, "Champ obligatoire.")
        return None
    if not isinstance(value, str):
        raise ValidationError(field, "Texte attendu.")
    v = value.strip()
    if len(v) < min_len or len(v) > max_len:
        raise ValidationError(field, f"Entre {min_len} et {max_len} caractères attendus.")
    return v


def _choices(value: Any, field: str, allowed: tuple[str, ...]) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError(field, "Liste attendue.")
    out: list[str] = []
    for item in value:
        if item not in allowed:
            raise ValidationError(field, f"Valeur inconnue : « {item} ».")
        if item not in out:
            out.append(item)
    return out


def _hhmm(value: Any, field: str) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise ValidationError(field, "Heure invalide (ex. 14:00).")
    m = re.fullmatch(r"(\d{1,2})\s*[:h]\s*(\d{2})?", value.strip().lower())
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise ValidationError(field, "Heure invalide (ex. 14:00).")
    return f"{int(m.group(1)):02d}:{int(m.group(2) or 0):02d}"


def validate_extras(data: dict[str, Any]) -> dict[str, Any]:
    """Champs enrichis de la fiche (sous-ensemble fourni)."""
    out: dict[str, Any] = {}
    if "whatsapp" in data:
        raw = data["whatsapp"]
        if raw in (None, ""):
            out["whatsapp"] = None
        else:
            from .establishment_rules import normalize_phone
            out["whatsapp"] = normalize_phone(raw)
    if "email" in data:
        v = _text(data["email"], "email", 120)
        if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", v):
            raise ValidationError("email", "Adresse e-mail invalide.")
        out["email"] = v.lower() if v else None
    if "website" in data:
        v = _text(data["website"], "website", 200)
        if v and not re.fullmatch(r"https?://[^\s]+", v):
            raise ValidationError("website", "Le site doit commencer par http:// ou https://.")
        out["website"] = v
    if "languages" in data:
        out["languages"] = _choices(data["languages"], "languages", LANGUAGES)
    if "payment_methods" in data:
        out["payment_methods"] = _choices(data["payment_methods"], "payment_methods", PAYMENT_METHODS)
    if "amenities" in data:
        out["amenities"] = _choices(data["amenities"], "amenities", AMENITIES)
    for name in ("check_in", "check_out"):
        if name in data:
            out[name] = _hhmm(data[name], name)
    if "price_range" in data:
        v = data["price_range"]
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 4):
            raise ValidationError("price_range", "Gamme de prix : 1 à 4.")
        out["price_range"] = v
    return out


def validate_offer(data: Any, *, partial: bool = False) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError("payload", "Corps de requête invalide.")
    allowed = {"kind", "label", "description", "price_amount", "price_unit", "capacity", "sort_order", "is_active", "amenities"}
    unknown = set(data) - allowed
    if unknown:
        raise ValidationError(sorted(unknown)[0], "Champ non modifiable.")
    out: dict[str, Any] = {}
    if "kind" in data:
        if data["kind"] not in OFFER_KINDS:
            raise ValidationError("kind", "Type : room ou service.")
        out["kind"] = data["kind"]
    if "label" in data or not partial:
        out["label"] = _text(data.get("label"), "label", 120, required=True, min_len=2)
    if "description" in data:
        out["description"] = _text(data["description"], "description", 500)
    if "price_amount" in data:
        v = data["price_amount"]
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 10_000_000_000):
            raise ValidationError("price_amount", "Prix invalide (entier en GNF).")
        out["price_amount"] = v
    if "price_unit" in data:
        out["price_unit"] = _text(data["price_unit"], "price_unit", 30)
    if "capacity" in data:
        v = data["capacity"]
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 50):
            raise ValidationError("capacity", "Capacité : 1 à 50.")
        out["capacity"] = v
    if "sort_order" in data:
        v = data["sort_order"]
        if isinstance(v, bool) or not isinstance(v, int) or not -1000 <= v <= 1000:
            raise ValidationError("sort_order", "Ordre invalide.")
        out["sort_order"] = v
    if "amenities" in data:
        out["amenities"] = _choices(data["amenities"], "amenities", ROOM_COMFORTS)
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            raise ValidationError("is_active", "Booléen attendu.")
        out["is_active"] = data["is_active"]
    if not out:
        raise ValidationError("payload", "Aucun champ à modifier.")
    return out


def validate_photo_meta(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError("payload", "Corps de requête invalide.")
    unknown = set(data) - {"caption", "offer_id", "sort_order"}
    if unknown:
        raise ValidationError(sorted(unknown)[0], "Champ non modifiable.")
    out: dict[str, Any] = {}
    if "caption" in data:
        out["caption"] = _text(data["caption"], "caption", 140)
    if "offer_id" in data:
        v = data["offer_id"]
        if v is not None and not (isinstance(v, str) and re.fullmatch(r"[0-9a-fA-F-]{36}", v)):
            raise ValidationError("offer_id", "Identifiant de type invalide.")
        out["offer_id"] = v
    if "sort_order" in data:
        v = data["sort_order"]
        if isinstance(v, bool) or not isinstance(v, int) or not -1000 <= v <= 1000:
            raise ValidationError("sort_order", "Ordre invalide.")
        out["sort_order"] = v
    if not out:
        raise ValidationError("payload", "Aucun champ à modifier.")
    return out


def validate_review(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValidationError("payload", "Corps de requête invalide.")
    rating = data.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ValidationError("rating", "La note doit être un entier de 1 à 5.")
    return {"rating": rating, "comment": _text(data.get("comment"), "comment", 1000)}


def check_photo_upload(content_type: str | None, size: int) -> str:
    """Retourne l'extension a utiliser ou leve ValidationError."""
    ext = PHOTO_TYPES.get((content_type or "").lower())
    if ext is None:
        raise ValidationError("file", "Format accepté : JPEG, PNG ou WebP.")
    if size <= 0 or size > PHOTO_MAX_BYTES:
        raise ValidationError("file", "Image trop lourde (maximum 5 Mo).")
    return ext


def short_name(full_name: str | None) -> str:
    """« Mamadou Barry » -> « Mamadou B. » (vie privee des auteurs d'avis)."""
    parts = (full_name or "").split()
    if not parts:
        return "Utilisateur"
    first = parts[0][:24]
    return f"{first} {parts[-1][0].upper()}." if len(parts) > 1 else first
