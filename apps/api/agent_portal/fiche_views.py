"""Fiche du lieu remplie par l'agent pendant la pose, dans la limite du forfait achete.

Pro Basic : nom, telephone, horaires, contacts, arrivee/depart.
Pro Plus  : en plus description, equipements, photos, tarifs et conforts.
L'agent n'agit que sur les interventions qui lui sont affectees et dont la commande est payee."""
from __future__ import annotations

from django.db import connection, transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from addresses import fiche
from addresses.claims import ClaimStorageError
from addresses.establishment_rules import (
    EstablishmentPlanError,
    EstablishmentValidationError,
    ensure_content_allowed,
    ensure_plan_allows,
    fiche_limits,
    plan_rights,
    validate_establishment_payload,
)
from addresses.establishments import (
    fetch_address_kind,
    fetch_establishment,
    insert_audit,
    resolve_address_capabilities,
    save_establishment,
)
from addresses.fiche_rules import MAX_PHOTOS, check_photo_upload, validate_offer, validate_photo_meta

from agent_installations.services import ADDRESS_CATEGORY_CHOICES

from .permissions import IsActiveFieldAgent

PERMS = [IsAuthenticated, IsActiveFieldAgent]


def _bad(exc: EstablishmentValidationError) -> Response:
    return Response({"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST)


def _category(request) -> str | None:
    return request.query_params.get("category")


def _agent_id(request) -> str | None:
    identity = getattr(request, "agent_identity", None)
    value = identity.get("user_id") if identity else None
    return str(value) if value else None


def agent_address_context(cursor, pending_id: str, agent_id: str, requested_category: str | None = None):
    """(erreur|None, address_id, capacites, categorie). Intervention affectee a l'agent, commande payee."""
    cursor.execute(
        """
        SELECT a.id::text, a.category
        FROM public.pending_installations pi
        JOIN public.orders o ON o.id = pi.order_id AND o.status = 'paid'
        JOIN public.addresses a ON a.beacon_id = pi.beacon_id
        WHERE pi.id = %s AND pi.assigned_agent_id = %s AND pi.status IN ('assigned', 'planned')
        LIMIT 2
        """,
        [pending_id, agent_id],
    )
    rows = cursor.fetchall()
    if len(rows) != 1:
        return Response({"detail": "Intervention introuvable ou non affectée."}, status=404), None, None, None
    address_id, category = rows[0]
    # La categorie n'est ecrite en base qu'a la finalisation de la pose : l'agent peut deja
    # avoir choisi un commerce a l'etape « Details ». Valeurs hors liste : ignorees.
    wanted = (requested_category or "").strip().lower()
    if wanted and wanted in ADDRESS_CATEGORY_CHOICES:
        category = wanted
    if category == "habitation":
        return Response({"detail": "Une habitation n'a pas de fiche de lieu."}, status=409), None, None, None
    return None, address_id, resolve_address_capabilities(cursor, address_id), category


def _media_context(cursor, pending_id: str, agent_id: str, category: str | None = None, creating: str | None = None):
    """Contexte + exige une fiche existante et le forfait Pro Plus (tarifs, photos)."""
    err, address_id, caps, _ = agent_address_context(cursor, pending_id, agent_id, category)
    if err:
        return err, None, None
    est = fetch_establishment(cursor, address_id)
    if est is None:
        return Response({"detail": "Enregistrez d'abord le nom du lieu.", "field": "business_name"}, status=409), None, None
    try:
        count = 0
        if creating == "offer":
            cursor.execute("SELECT count(*) FROM public.establishment_offers WHERE establishment_id = %s", [est["id"]])
            count = int(cursor.fetchone()[0])
        elif creating == "photo":
            count = fiche.count_photos(cursor, est["id"])
        ensure_content_allowed(caps, kind=creating, current_count=count)
    except EstablishmentPlanError as exc:
        return Response({"detail": str(exc)}, status=403), None, None
    return None, address_id, est["id"]


class AgentFicheView(APIView):
    permission_classes = PERMS

    def get(self, request, pending_installation_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        with connection.cursor() as cursor:
            err, address_id, caps, category = agent_address_context(cursor, str(pending_installation_id), agent, _category(request))
            if err:
                return err
            est = fetch_establishment(cursor, address_id)
            data = {"address": {"status": "active", "category": category, "visibility": "private"}, "establishment": est, "offers": [], "photos": [], **plan_rights(caps), **fiche_limits(caps)}
            if est:
                data["offers"] = fiche.list_offers(cursor, est["id"], include_inactive=True)
                data["photos"] = fiche.list_photos(cursor, est["id"])
            return Response(data)

    def put(self, request, pending_installation_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        try:
            fields = validate_establishment_payload(request.data, require_name=False)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, caps, _ = agent_address_context(cursor, str(pending_installation_id), agent, _category(request))
            if err:
                return err
            try:
                ensure_plan_allows(fields, caps)
            except EstablishmentPlanError as exc:
                return Response({"detail": str(exc)}, status=403)
            if fetch_establishment(cursor, address_id) is None and "business_name" not in fields:
                return Response({"detail": "Le nom du lieu est obligatoire pour créer la fiche.", "field": "business_name"}, status=400)
            before, after = save_establishment(cursor, address_id, fields)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_save", entity_id=address_id, before=before, after=after)
        return Response({"establishment": after, **plan_rights(caps)})


class AgentOffersView(APIView):
    permission_classes = PERMS

    def post(self, request, pending_installation_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        try:
            fields = validate_offer(request.data)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, eid = _media_context(cursor, str(pending_installation_id), agent, _category(request), "offer")
            if err:
                return err
            try:
                created = fiche.create_offer(cursor, eid, fields)
            except EstablishmentValidationError as exc:
                return _bad(exc)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_offer_create", entity_id=address_id, before=None, after=created)
        return Response(created, status=status.HTTP_201_CREATED)


class AgentOfferDetailView(APIView):
    permission_classes = PERMS

    def put(self, request, pending_installation_id, offer_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        try:
            fields = validate_offer(request.data, partial=True)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, eid = _media_context(cursor, str(pending_installation_id), agent, _category(request))
            if err:
                return err
            before, after = fiche.update_offer(cursor, eid, str(offer_id), fields)
            if after is None:
                return Response({"detail": "Type introuvable."}, status=404)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_offer_update", entity_id=address_id, before=before, after=after)
        return Response(after)

    def delete(self, request, pending_installation_id, offer_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, eid = _media_context(cursor, str(pending_installation_id), agent, _category(request))
            if err:
                return err
            before = fiche.delete_offer(cursor, eid, str(offer_id))
            if before is None:
                return Response({"detail": "Type introuvable."}, status=404)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_offer_delete", entity_id=address_id, before=before, after=None)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AgentPhotosView(APIView):
    permission_classes = PERMS

    def post(self, request, pending_installation_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Aucune image reçue.", "field": "file"}, status=400)
        try:
            ext = check_photo_upload(getattr(upload, "content_type", None), upload.size)
            meta = validate_photo_meta({k: (request.data.get(k) or None) for k in ("caption", "offer_id") if k in request.data})
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, eid = _media_context(cursor, str(pending_installation_id), agent, _category(request), "photo")
            if err:
                return err
            if fiche.count_photos(cursor, eid) >= MAX_PHOTOS:
                return Response({"detail": f"Maximum {MAX_PHOTOS} photos par lieu."}, status=409)
            path = fiche.new_photo_path(eid, ext)
            try:
                fiche.storage_upload(path, upload.read(), upload.content_type)
            except ClaimStorageError:
                return Response({"detail": "Le stockage des images est indisponible. Réessayez."}, status=502)
            try:
                photo = fiche.add_photo(cursor, eid, path=path, caption=meta.get("caption"), offer_id=meta.get("offer_id"))
            except EstablishmentValidationError as exc:
                fiche.storage_delete(path)
                return _bad(exc)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_photo_add", entity_id=address_id, before=None, after=photo)
        return Response(photo, status=status.HTTP_201_CREATED)


class AgentPhotoDetailView(APIView):
    permission_classes = PERMS

    def put(self, request, pending_installation_id, photo_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        try:
            fields = validate_photo_meta(request.data)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, eid = _media_context(cursor, str(pending_installation_id), agent, _category(request))
            if err:
                return err
            try:
                ok = fiche.update_photo(cursor, eid, str(photo_id), fields)
            except EstablishmentValidationError as exc:
                return _bad(exc)
            if not ok:
                return Response({"detail": "Photo introuvable."}, status=404)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_photo_update", entity_id=address_id, before=None, after={"photo_id": str(photo_id), **fields})
        return Response({"ok": True})

    def delete(self, request, pending_installation_id, photo_id):
        agent = _agent_id(request)
        if not agent:
            return Response({"detail": "Authentification agent requise."}, status=401)
        with transaction.atomic(), connection.cursor() as cursor:
            err, address_id, eid = _media_context(cursor, str(pending_installation_id), agent, _category(request))
            if err:
                return err
            path = fiche.delete_photo(cursor, eid, str(photo_id))
            if path is False:
                return Response({"detail": "Photo introuvable."}, status=404)
            insert_audit(cursor, actor_id=agent, action="establishment.agent_photo_delete", entity_id=address_id, before={"photo_id": str(photo_id)}, after=None)
        if path:
            fiche.storage_delete(path)
        return Response(status=status.HTTP_204_NO_CONTENT)
