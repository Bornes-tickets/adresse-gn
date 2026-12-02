"""Acces API du proprietaire (capacite API_ACCESS, forfait Multi-sites) : cles, authentification, quotas.

- Cle au format `agn_live_<aleatoire>`, montree une seule fois ; seule son empreinte SHA-256 est stockee.
- Lecture seule : les routes /api/v1/partner/ ne modifient rien.
- Le droit API_ACCESS est reverifie a chaque appel (un forfait qui prend fin coupe l'acces).
- Quota : 10 000 appels par mois et par cle ; 3 cles actives maximum par proprietaire."""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from django.db import connection
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed, Throttled

from addresses.establishments import resolve_address_capabilities
from entitlements import API_ACCESS

KEY_PREFIX = "agn_live_"
MAX_KEYS = 3
DEFAULT_QUOTA = 10000


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def has_api_access(cursor, owner_id: str) -> bool:
    cursor.execute("SELECT id::text FROM public.addresses WHERE owner_id = %s AND beacon_id IS NOT NULL", [owner_id])
    return any(API_ACCESS in resolve_address_capabilities(cursor, r[0]) for r in cursor.fetchall())


def create_key(owner_id: str, name: str) -> dict:
    key = KEY_PREFIX + secrets.token_urlsafe(30)
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO public.api_keys (owner_id, key_hash, key_prefix, name, quota_month) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING id::text",
            [owner_id, hash_key(key), key[: len(KEY_PREFIX) + 4], name, DEFAULT_QUOTA],
        )
        key_id = cursor.fetchone()[0]
    return {"id": key_id, "key": key, "key_prefix": key[: len(KEY_PREFIX) + 4], "name": name}


@dataclass(frozen=True)
class ApiKeyPrincipal:
    id: str  # proprietaire de la cle
    key_id: str
    email: str | None = None
    role: str | None = "api_key"

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def is_anonymous(self) -> bool:
        return False


class ApiKeyAuthentication(BaseAuthentication):
    """`Authorization: Api-Key <cle>` (ou en-tete `X-API-Key`)."""

    def authenticate_header(self, request):
        return "Api-Key"

    def authenticate(self, request):
        raw = None
        auth = get_authorization_header(request).split()
        if len(auth) == 2 and auth[0].lower() == b"api-key":
            raw = auth[1].decode(errors="ignore")
        elif request.headers.get("X-API-Key"):
            raw = request.headers["X-API-Key"].strip()
        if not raw:
            return None
        if not raw.startswith(KEY_PREFIX):
            raise AuthenticationFailed("Clé API invalide.")
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT k.id::text, k.owner_id::text, k.quota_month, p.account_status "
                "FROM public.api_keys k JOIN public.profiles p ON p.id = k.owner_id "
                "WHERE k.key_hash = %s AND k.active AND k.revoked_at IS NULL",
                [hash_key(raw)],
            )
            row = cursor.fetchone()
            if row is None:
                raise AuthenticationFailed("Clé API invalide ou révoquée.")
            key_id, owner_id, quota, status_ = row
            if status_ != "active":
                raise AuthenticationFailed("Compte inactif.")
            if not has_api_access(cursor, owner_id):
                raise AuthenticationFailed("Votre forfait n'inclut plus l'accès API.")
            cursor.execute(
                "SELECT count(*) FROM public.api_usage WHERE key_id = %s AND ts >= date_trunc('month', now())",
                [key_id],
            )
            if cursor.fetchone()[0] >= (quota or DEFAULT_QUOTA):
                raise Throttled(detail="Quota mensuel de la clé atteint.")
            cursor.execute("UPDATE public.api_keys SET last_used_at = now() WHERE id = %s", [key_id])
        return ApiKeyPrincipal(id=owner_id, key_id=key_id), None


def log_usage(key_id: str, endpoint: str, code: int) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO public.api_usage (key_id, endpoint, response_code) VALUES (%s, %s, %s)",
            [key_id, endpoint[:120], code],
        )
