"""Regles de validation de la fiche d'un lieu (etablissement) Adresse GN.

Module pur (aucun acces base, aucun import Django) pour etre teste seul.
Horaires acceptes par jour : "08:00-20:00", "8h-20h30", plusieurs plages "08:00-12:00,15:00-19:00",
"24/7" ou "closed". Les valeurs sont normalisees a l'enregistrement.
"""
from __future__ import annotations

import re
from typing import Any

from entitlements import BUSINESS_MEDIA_HOURS, BUSINESS_PROFILE, has_capability

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
EXTRA_PROFILE_FIELDS = frozenset({"whatsapp", "email", "website", "languages", "payment_methods", "price_range", "check_in", "check_out"})
EXTRA_MEDIA_FIELDS = frozenset({"amenities"})
PROFILE_FIELDS = frozenset({"business_name", "phone", "opening_hours"}) | EXTRA_PROFILE_FIELDS
MEDIA_FIELDS = frozenset({"description", "cover_url"}) | EXTRA_MEDIA_FIELDS
ALL_FIELDS = PROFILE_FIELDS | MEDIA_FIELDS

_RANGE = re.compile(r"^(\d{1,2})\s*[:h]\s*(\d{2})?\s*-\s*(\d{1,2})\s*[:h]\s*(\d{2})?$")
_ALWAYS = re.compile(r"^(24\s*/\s*7|24\s*h(\s*/\s*24)?|24h24)$")
_CLOSED = re.compile(r"^(closed|ferme|fermé)$")


class EstablishmentValidationError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def normalize_day_value(value: Any, field: str = "opening_hours") -> str:
    if not isinstance(value, str):
        raise EstablishmentValidationError(field, "Horaire invalide (texte attendu).")
    text = value.strip().lower().replace("–", "-").replace("—", "-")
    if _ALWAYS.match(text):
        return "24/7"
    if _CLOSED.match(text):
        return "closed"
    parts = [p for p in re.split(r"[,;]", text) if p.strip()]
    if not parts or len(parts) > 3:
        raise EstablishmentValidationError(field, "Horaire invalide : 1 à 3 plages, par exemple 08:00-12:00,15:00-19:00.")
    out: list[str] = []
    for part in parts:
        m = _RANGE.match(part.strip())
        if not m:
            raise EstablishmentValidationError(field, f"Plage horaire invalide : « {part.strip()} » (attendu 08:00-20:00).")
        h1, m1, h2, m2 = int(m.group(1)), int(m.group(2) or 0), int(m.group(3)), int(m.group(4) or 0)
        if h1 > 23 or m1 > 59 or h2 > 24 or m2 > 59:
            raise EstablishmentValidationError(field, f"Heure hors limites dans « {part.strip()} ».")
        start, end = h1 * 60 + m1, h2 * 60 + m2
        if end > 1440:
            raise EstablishmentValidationError(field, f"Heure hors limites dans « {part.strip()} ».")
        if start == end:
            raise EstablishmentValidationError(field, f"Ouverture et fermeture identiques dans « {part.strip()} ».")
        if start == 0 and end == 1440 and len(parts) == 1:
            return "24/7"
        out.append(f"{_hhmm(start)}-{_hhmm(end)}")
    return ",".join(out)


def normalize_opening_hours(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise EstablishmentValidationError("opening_hours", "Les horaires doivent être un objet (jour → plage).")
    if len(value) > 14:
        raise EstablishmentValidationError("opening_hours", "Trop de jours dans les horaires.")
    result: dict[str, str] = {}
    for raw_key, raw_val in value.items():
        key = str(raw_key).strip().lower()
        normalized = normalize_day_value(raw_val)
        if key in DAYS:
            result[key] = normalized
        elif re.fullmatch(r"[a-z_]{2,32}", key) and normalized == "24/7":
            result[key] = normalized  # ex. {"reception": "24/7"}
        else:
            raise EstablishmentValidationError("opening_hours", f"Jour inconnu : « {raw_key} » (mon, tue, wed, thu, fri, sat, sun).")
    return result or None


def normalize_phone(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise EstablishmentValidationError("phone", "Téléphone invalide.")
    cleaned = re.sub(r"[\s.\-()]", "", value)
    if not cleaned:
        return None
    if re.fullmatch(r"\d{9}", cleaned):
        cleaned = "+224" + cleaned
    elif re.fullmatch(r"224\d{9}", cleaned):
        cleaned = "+" + cleaned
    elif re.fullmatch(r"00\d{8,15}", cleaned):
        cleaned = "+" + cleaned[2:]
    if not re.fullmatch(r"\+?\d{8,15}", cleaned):
        raise EstablishmentValidationError("phone", "Téléphone invalide (ex. +224 620 00 00 00).")
    return cleaned


def validate_establishment_payload(data: Any, *, require_name: bool) -> dict[str, Any]:
    """Retourne uniquement les champs fournis, normalises. Lève EstablishmentValidationError."""
    if not isinstance(data, dict):
        raise EstablishmentValidationError("payload", "Corps de requête invalide.")
    unknown = set(data) - ALL_FIELDS
    if unknown:
        raise EstablishmentValidationError(sorted(unknown)[0], "Champ non modifiable.")
    cleaned: dict[str, Any] = {}
    if "business_name" in data:
        name = data["business_name"]
        if not isinstance(name, str) or not (2 <= len(name.strip()) <= 120):
            raise EstablishmentValidationError("business_name", "Le nom du lieu doit faire entre 2 et 120 caractères.")
        cleaned["business_name"] = name.strip()
    elif require_name:
        raise EstablishmentValidationError("business_name", "Le nom du lieu est obligatoire.")
    if "phone" in data:
        cleaned["phone"] = normalize_phone(data["phone"])
    if "opening_hours" in data:
        cleaned["opening_hours"] = normalize_opening_hours(data["opening_hours"])
    if "description" in data:
        desc = data["description"]
        if desc is not None and not isinstance(desc, str):
            raise EstablishmentValidationError("description", "Description invalide.")
        desc = (desc or "").strip()
        if len(desc) > 1000:
            raise EstablishmentValidationError("description", "La description dépasse 1000 caractères.")
        cleaned["description"] = desc or None
    if "cover_url" in data:
        url = data["cover_url"]
        if url is not None and not isinstance(url, str):
            raise EstablishmentValidationError("cover_url", "Adresse de l'image invalide.")
        url = (url or "").strip()
        if url and (not url.startswith("https://") or len(url) > 500 or re.search(r"\s", url)):
            raise EstablishmentValidationError("cover_url", "L'image doit être une adresse https valide.")
        cleaned["cover_url"] = url or None
    extras_in = {k: v for k, v in data.items() if k in EXTRA_PROFILE_FIELDS | EXTRA_MEDIA_FIELDS}
    if extras_in:
        from .fiche_rules import validate_extras
        cleaned.update(validate_extras(extras_in))
    if not cleaned:
        raise EstablishmentValidationError("payload", "Aucun champ à modifier.")
    return cleaned

class EstablishmentPlanError(Exception):
    """Le forfait de l'adresse n'autorise pas la modification demandee."""


def plan_rights(capabilities: Any) -> dict[str, bool]:
    return {
        "can_edit_profile": has_capability(capabilities, BUSINESS_PROFILE),
        "can_edit_media": has_capability(capabilities, BUSINESS_MEDIA_HOURS),
    }


BASIC_MAX_OFFERS = 10
BASIC_MAX_PHOTOS = 10


def fiche_limits(capabilities: Any) -> dict[str, int | None]:
    """Plafonds de contenu : Pro Basic limite (10), Pro Plus sans plafond propre."""
    if has_capability(capabilities, BUSINESS_MEDIA_HOURS):
        return {"max_offers": None, "max_photos": None}
    return {"max_offers": BASIC_MAX_OFFERS, "max_photos": BASIC_MAX_PHOTOS}


def ensure_content_allowed(capabilities: Any, *, kind: str | None = None, current_count: int = 0) -> None:
    """Offres et photos : fiche etablissement requise (Pro Basic ou Pro Plus).
    Pro Basic est limite a 10 offres et 10 photos ; Pro Plus n'a pas ce plafond."""
    if not plan_rights(capabilities)["can_edit_profile"]:
        raise EstablishmentPlanError(
            "Le forfait de cette adresse ne comprend pas de fiche établissement (Pro Basic ou Pro Plus)."
        )
    if kind is None:
        return
    limits = fiche_limits(capabilities)
    cap = limits["max_offers"] if kind == "offer" else limits["max_photos"]
    if cap is not None and current_count >= cap:
        label = "types/tarifs" if kind == "offer" else "photos"
        raise EstablishmentPlanError(f"Le forfait Pro Basic est limité à {cap} {label}. Passez au forfait Pro Plus pour en ajouter davantage.")


def ensure_plan_allows(fields: Any, capabilities: Any) -> None:
    """Nom, telephone, horaires : fiche etablissement (Pro Basic ou Pro Plus).
    Description et image : fiche enrichie (Pro Plus)."""
    rights = plan_rights(capabilities)
    if set(fields) & PROFILE_FIELDS and not rights["can_edit_profile"]:
        raise EstablishmentPlanError(
            "Le forfait de cette adresse ne comprend pas de fiche établissement (Pro Basic ou Pro Plus)."
        )
    if set(fields) & MEDIA_FIELDS and not rights["can_edit_media"]:
        raise EstablishmentPlanError(
            "La description, l'image, les équipements, les photos et les tarifs nécessitent le forfait Pro Plus."
        )
