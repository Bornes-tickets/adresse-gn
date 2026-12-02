"""Comptes d'equipe : le proprietaire (forfait avec team_accounts) donne a d'autres comptes existants
la gestion de la fiche de ses lieux (infos, tarifs, photos, reponses aux avis). Rien d'autre :
ni suspension de balise, ni commandes, ni equipe. Maximum 5 personnes."""
from __future__ import annotations

from django.db import connection, transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from addresses.establishments import insert_audit, resolve_address_capabilities
from entitlements import TEAM_ACCOUNTS

MAX_TEAM = 5


def _uid(request) -> str:
    return str(request.user.id)


def _can_manage_team(cursor, user_id: str) -> bool:
    cursor.execute("SELECT id::text FROM public.addresses WHERE owner_id = %s AND beacon_id IS NOT NULL", [user_id])
    return any(TEAM_ACCOUNTS in resolve_address_capabilities(cursor, r[0]) for r in cursor.fetchall())


class OwnerTeamView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        uid = _uid(request)
        with connection.cursor() as cursor:
            can = _can_manage_team(cursor, uid)
            cursor.execute(
                """
                SELECT t.member_id::text, COALESCE(NULLIF(p.full_name, ''), 'Sans nom'), au.email, t.role, t.created_at
                FROM public.owner_team_members t
                JOIN public.profiles p ON p.id = t.member_id
                LEFT JOIN auth.users au ON au.id = t.member_id
                WHERE t.owner_id = %s ORDER BY t.created_at
                """,
                [uid],
            )
            members = [{"member_id": r[0], "name": r[1], "email": r[2], "role": r[3], "since": r[4].isoformat()}
                       for r in cursor.fetchall()]
            cursor.execute(
                """
                SELECT a.id::text, COALESCE(NULLIF(e.business_name, ''), NULLIF(a.name, ''), b.public_number, 'Adresse'),
                       COALESCE(b.public_number, '—'), COALESCE(NULLIF(po.full_name, ''), 'Propriétaire')
                FROM public.owner_team_members t
                JOIN public.addresses a ON a.owner_id = t.owner_id
                LEFT JOIN public.beacons b ON b.id = a.beacon_id
                LEFT JOIN public.establishments e ON e.address_id = a.id
                LEFT JOIN public.profiles po ON po.id = t.owner_id
                WHERE t.member_id = %s AND a.category <> 'habitation'
                ORDER BY 2
                """,
                [uid],
            )
            shared = [{"address_id": r[0], "name": r[1], "beacon_number": r[2], "owner_name": r[3]} for r in cursor.fetchall()]
        return Response({"can_manage": can, "max_members": MAX_TEAM, "members": members, "shared_with_me": shared})

    def post(self, request):
        uid = _uid(request)
        email = str((request.data or {}).get("email") or "").strip().lower()
        if "@" not in email:
            return Response({"detail": "Saisissez l'adresse email du compte à ajouter.", "field": "email"}, status=400)
        with transaction.atomic(), connection.cursor() as cursor:
            if not _can_manage_team(cursor, uid):
                return Response({"detail": "Les comptes d'équipe sont inclus dans le forfait Pro Plus."}, status=403)
            cursor.execute(
                "SELECT p.id::text, p.role, p.account_status FROM auth.users au JOIN public.profiles p ON p.id = au.id "
                "WHERE lower(au.email) = %s LIMIT 1",
                [email],
            )
            row = cursor.fetchone()
            if not row:
                return Response({"detail": "Aucun compte avec cet email. La personne doit d'abord créer son compte Adresse GN.", "field": "email"}, status=404)
            member_id, role, status_ = row
            if member_id == uid:
                return Response({"detail": "Vous êtes déjà propriétaire de ces lieux.", "field": "email"}, status=400)
            if role != "user" or status_ != "active":
                return Response({"detail": "Seul un compte utilisateur actif peut rejoindre l'équipe.", "field": "email"}, status=400)
            cursor.execute("SELECT count(*) FROM public.owner_team_members WHERE owner_id = %s", [uid])
            if cursor.fetchone()[0] >= MAX_TEAM:
                return Response({"detail": f"Maximum {MAX_TEAM} personnes dans l'équipe."}, status=409)
            cursor.execute(
                "INSERT INTO public.owner_team_members (owner_id, member_id) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING id",
                [uid, member_id],
            )
            if cursor.fetchone() is None:
                return Response({"detail": "Cette personne fait déjà partie de votre équipe."}, status=409)
            insert_audit(cursor, actor_id=uid, action="owner.team_add", entity_id=member_id, before=None, after={"role": "manager"})
        return Response({"ok": True}, status=201)


class OwnerTeamMemberView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, member_id):
        uid = _uid(request)
        with transaction.atomic(), connection.cursor() as cursor:
            # le proprietaire retire un membre ; un membre peut aussi quitter l'equipe
            cursor.execute(
                "DELETE FROM public.owner_team_members WHERE member_id = %s AND (owner_id = %s OR member_id = %s) RETURNING owner_id::text",
                [str(member_id), uid, uid],
            ) if str(member_id) == uid else cursor.execute(
                "DELETE FROM public.owner_team_members WHERE member_id = %s AND owner_id = %s RETURNING owner_id::text",
                [str(member_id), uid],
            )
            rows = cursor.fetchall()
            if not rows:
                return Response({"detail": "Membre introuvable."}, status=404)
            insert_audit(cursor, actor_id=uid, action="owner.team_remove", entity_id=str(member_id), before=None, after=None)
        return Response(status=204)


class OwnerApiKeysView(APIView):
    """Cles API du proprietaire (forfait avec acces API). La cle complete n'est montree qu'a la creation."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .api_keys import MAX_KEYS, has_api_access
        uid = _uid(request)
        with connection.cursor() as cursor:
            can = has_api_access(cursor, uid)
            cursor.execute(
                "SELECT id::text, name, key_prefix, created_at, last_used_at, "
                "(SELECT count(*) FROM public.api_usage u WHERE u.key_id = k.id AND u.ts >= date_trunc('month', now())) "
                "FROM public.api_keys k WHERE owner_id = %s AND revoked_at IS NULL AND active ORDER BY created_at",
                [uid],
            )
            keys = [{"id": r[0], "name": r[1], "prefix": r[2], "created_at": r[3].isoformat(),
                     "last_used_at": r[4].isoformat() if r[4] else None, "calls_this_month": int(r[5])}
                    for r in cursor.fetchall()]
        return Response({"can_use": can, "max_keys": MAX_KEYS, "keys": keys})

    def post(self, request):
        from .api_keys import MAX_KEYS, create_key, has_api_access
        uid = _uid(request)
        name = str((request.data or {}).get("name") or "").strip()[:60] or "Ma clé"
        with transaction.atomic(), connection.cursor() as cursor:
            if not has_api_access(cursor, uid):
                return Response({"detail": "L'accès API est inclus dans le forfait Multi-sites."}, status=403)
            cursor.execute("SELECT count(*) FROM public.api_keys WHERE owner_id = %s AND revoked_at IS NULL AND active", [uid])
            if cursor.fetchone()[0] >= MAX_KEYS:
                return Response({"detail": f"Maximum {MAX_KEYS} clés actives. Révoquez-en une d'abord."}, status=409)
        created = create_key(uid, name)
        with connection.cursor() as cursor:
            insert_audit(cursor, actor_id=uid, action="owner.api_key_create", entity_id=created["id"], before=None, after={"name": name})
        return Response(created, status=201)


class OwnerApiKeyDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, key_id):
        uid = _uid(request)
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "UPDATE public.api_keys SET revoked_at = now(), active = false WHERE id = %s AND owner_id = %s AND revoked_at IS NULL RETURNING id",
                [str(key_id), uid],
            )
            if cursor.fetchone() is None:
                return Response({"detail": "Clé introuvable."}, status=404)
            insert_audit(cursor, actor_id=uid, action="owner.api_key_revoke", entity_id=str(key_id), before=None, after=None)
        return Response(status=204)
