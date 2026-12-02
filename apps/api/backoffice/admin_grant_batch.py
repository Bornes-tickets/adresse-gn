"""Import en lot d'adresses et d'installations (offre Institutionnelle / grands comptes).

Une ligne = un lieu. Chaque ligne est traitee dans sa propre sous-transaction : une ligne en erreur
n'empeche pas les autres. Le forfait, le proprietaire et l'agent sont communs a tout l'import.
Colonnes (separateur ; , ou tabulation) : nom ; commune ; type ; latitude ; longitude ; note d'acces
Seuls nom et commune sont obligatoires. Maximum 100 lignes par import."""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from typing import Any

from django.db import connection, transaction

from .admin_grant_installation import grant_installation_without_order

MAX_ROWS = 100
PLACE_TYPES = {
    "habitation": "home", "maison": "home", "home": "home",
    "commerce": "shop", "boutique": "shop", "shop": "shop",
    "restaurant": "restaurant", "hotel": "hotel", "hôtel": "hotel",
    "sante": "health", "santé": "health", "health": "health", "clinique": "health", "pharmacie": "health",
    "bureau": "office", "office": "office", "administration": "office",
    "ecole": "school", "école": "school", "school": "school",
    "autre": "other", "other": "other", "": "other",
}


def _norm(value: str) -> str:
    text = unicodedata.normalize("NFD", str(value or "").strip().lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn")).strip()


def _load_communes() -> dict[str, str]:
    with connection.cursor() as cursor:
        cursor.execute("SELECT id::text, COALESCE(code, ''), name FROM public.communes WHERE is_active IS TRUE")
        index: dict[str, str] = {}
        for cid, code, name in cursor.fetchall():
            index[_norm(name)] = cid
            if code:
                index[_norm(code)] = cid
        return index


def parse_rows(text: str) -> list[dict[str, Any]]:
    raw = (text or "").strip()
    if not raw:
        raise ValueError("Collez au moins une ligne.")
    first = raw.splitlines()[0]
    delimiter = max((";", "\t", ","), key=first.count)
    rows = [r for r in csv.reader(io.StringIO(raw), delimiter=delimiter) if any(c.strip() for c in r)]
    if rows and _norm(rows[0][0]) in {"nom", "name", "lieu"}:
        rows = rows[1:]
    if not rows:
        raise ValueError("Aucune ligne de données.")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"Maximum {MAX_ROWS} lignes par import ({len(rows)} reçues). Découpez le fichier.")
    return [
        {"line": i, "name": (r[0] if len(r) > 0 else "").strip(), "commune": (r[1] if len(r) > 1 else "").strip(),
         "type": (r[2] if len(r) > 2 else "").strip(), "lat": (r[3] if len(r) > 3 else "").strip(),
         "lng": (r[4] if len(r) > 4 else "").strip(), "note": (r[5] if len(r) > 5 else "").strip()}
        for i, r in enumerate(rows, start=1)
    ]


def run_batch(*, actor_id: str, owner_id: str, plan_code: str, agent_id: str | None, text: str) -> dict[str, Any]:
    rows = parse_rows(text)
    communes = _load_communes()
    results: list[dict[str, Any]] = []
    for row in rows:
        entry = {"line": row["line"], "name": row["name"], "status": "ok", "detail": ""}
        try:
            if not row["name"]:
                raise ValueError("Nom du lieu manquant.")
            commune_id = communes.get(_norm(row["commune"]))
            if not commune_id:
                raise ValueError(f"Commune inconnue : « {row['commune']} ».")
            place_type = PLACE_TYPES.get(_norm(row["type"]) if row["type"] else "")
            if place_type is None:
                raise ValueError(f"Type inconnu : « {row['type']} ».")
            if bool(row["lat"]) != bool(row["lng"]):
                raise ValueError("Latitude et longitude vont ensemble.")
            lat = float(row["lat"].replace(",", ".")) if row["lat"] else None
            lng = float(row["lng"].replace(",", ".")) if row["lng"] else None
            with transaction.atomic():
                out = grant_installation_without_order(
                    actor_id=actor_id, owner_id=owner_id, plan_code=plan_code, place_name=row["name"],
                    place_type=place_type, commune_id=commune_id, latitude=lat, longitude=lng,
                    access_point_note=row["note"] or None, agent_id=agent_id or None,
                )
            entry["detail"] = out["order_ref"]
        except Exception as exc:  # une ligne en erreur ne bloque pas les autres
            entry["status"] = "erreur"
            entry["detail"] = str(exc) or exc.__class__.__name__
        results.append(entry)
    created = sum(1 for r in results if r["status"] == "ok")
    report = ["Ligne;Lieu;Résultat;Détail"] + [
        f"{r['line']};{r['name'].replace(';', ',')};{r['status']};{str(r['detail']).replace(';', ',')}" for r in results
    ]
    return {
        "ok": True, "created": created, "errors": len(results) - created, "total": len(results),
        "client_export": {
            "kind": "text_report", "filename": "rapport-import-adresses.csv", "content": "﻿" + "\n".join(report),
            "summary": f"Import terminé : {created} adresse(s) créée(s), {len(results) - created} en erreur sur {len(results)}. Le rapport a été téléchargé.",
        },
    }


def communes_reference_report() -> dict[str, Any]:
    """Liste des communes avec ou sans position de reference : une ligne d'import sans GPS n'est acceptee
    que dans une commune ayant un contour ou au moins une adresse deja localisee."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COALESCE(c.code, ''), c.name, (c.boundary IS NOT NULL),
                   (SELECT count(*) FROM public.addresses a WHERE a.commune_id = c.id AND a.location IS NOT NULL),
                   (c.reference_point IS NOT NULL)
            FROM public.communes c WHERE c.is_active IS TRUE ORDER BY c.name, c.code
            """
        )
        rows = cursor.fetchall()
    lines = ["Code;Commune;Contour;Adresses localisees;Position provisoire (prefecture);GPS obligatoire dans l'import"]
    missing = 0
    for code, name, has_boundary, count, has_ref in rows:
        needs = not has_boundary and int(count) == 0 and not has_ref
        missing += 1 if needs else 0
        lines.append(f"{code};{str(name).replace(';', ',')};{'oui' if has_boundary else 'non'};{int(count)};{'oui' if has_ref and not has_boundary else 'non'};{'OUI' if needs else 'non'}")
    return {
        "ok": True, "missing": missing, "total": len(rows),
        "client_export": {
            "kind": "text_report", "filename": "communes-position-reference.csv", "content": "\ufeff" + "\n".join(lines),
            "summary": f"{missing} commune(s) sur {len(rows)} n'ont aucune position de référence : "
                       "les lignes d'import de ces communes doivent contenir latitude et longitude. La liste a été téléchargée.",
        },
    }
