"""Administration de la fiche enrichie d'un lieu : tarifs, photos, moderation des avis."""
from __future__ import annotations

from django.db import connection, transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from addresses.establishment_rules import (
    EstablishmentPlanError,
    EstablishmentValidationError,
    ensure_content_allowed,
    fiche_limits,
    plan_rights,
)
from addresses.establishments import (
    fetch_address_kind,
    fetch_establishment,
    insert_audit,
    resolve_address_capabilities,
)
from addresses import fiche
from addresses.fiche_rules import (
    MAX_PHOTOS,
    check_photo_upload,
    validate_offer,
    validate_photo_meta,
)
from addresses.claims import ClaimStorageError

from .address_views import IsAddressBackofficeUser


def _bad(exc: EstablishmentValidationError) -> Response:
    return Response({"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST)


def _context(cursor, address_id: str, creating: str | None = None):
    """(erreur|None, establishment_id, capacites). Exige une fiche existante et un forfait Pro (limites Pro Basic sur creation)."""
    kind = fetch_address_kind(cursor, address_id, for_update=True)
    if kind is None:
        return Response({"detail": "Adresse introuvable."}, status=404), None, None
    if kind["category"] == "habitation":
        return Response({"detail": "Une habitation n'a pas de fiche de lieu."}, status=409), None, None
    est = fetch_establishment(cursor, address_id)
    if est is None:
        return Response({"detail": "Créez d'abord la fiche du lieu (nom obligatoire)."}, status=409), None, None
    caps = resolve_address_capabilities(cursor, address_id)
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
    return None, est["id"], caps


class AddressFicheView(APIView):
    permission_classes = [IsAddressBackofficeUser]

    def get(self, request, address_id):
        with connection.cursor() as cursor:
            kind = fetch_address_kind(cursor, str(address_id))
            if kind is None:
                return Response({"detail": "Adresse introuvable."}, status=404)
            est = fetch_establishment(cursor, str(address_id))
            caps = resolve_address_capabilities(cursor, str(address_id))
            data = {"address": kind, "establishment": est, **plan_rights(caps), **fiche_limits(caps)}
            if est:
                eid = est["id"]
                data["offers"] = fiche.list_offers(cursor, eid, include_inactive=True)
                data["photos"] = fiche.list_photos(cursor, eid)
                data["rating"] = fiche.rating_summary(cursor, eid)
                data["reviews"] = fiche.list_reviews(cursor, eid, limit=100, include_hidden=True)
            return Response(data)


class AddressOffersView(APIView):
    permission_classes = [IsAddressBackofficeUser]

    def post(self, request, address_id):
        try:
            fields = validate_offer(request.data)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, eid, _ = _context(cursor, str(address_id), "offer")
            if err:
                return err
            try:
                created = fiche.create_offer(cursor, eid, fields)
            except EstablishmentValidationError as exc:
                return _bad(exc)
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action="establishment.offer_create",
                         entity_id=str(address_id), before=None, after=created)
        return Response(created, status=status.HTTP_201_CREATED)


class AddressOfferDetailView(APIView):
    permission_classes = [IsAddressBackofficeUser]

    def put(self, request, address_id, offer_id):
        try:
            fields = validate_offer(request.data, partial=True)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, eid, _ = _context(cursor, str(address_id))
            if err:
                return err
            before, after = fiche.update_offer(cursor, eid, str(offer_id), fields)
            if after is None:
                return Response({"detail": "Type introuvable."}, status=404)
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action="establishment.offer_update",
                         entity_id=str(address_id), before=before, after=after)
        return Response(after)

    def delete(self, request, address_id, offer_id):
        with transaction.atomic(), connection.cursor() as cursor:
            err, eid, _ = _context(cursor, str(address_id))
            if err:
                return err
            before = fiche.delete_offer(cursor, eid, str(offer_id))
            if before is None:
                return Response({"detail": "Type introuvable."}, status=404)
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action="establishment.offer_delete",
                         entity_id=str(address_id), before=before, after=None)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AddressPhotosView(APIView):
    permission_classes = [IsAddressBackofficeUser]

    def post(self, request, address_id):
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Aucune image reçue.", "field": "file"}, status=400)
        try:
            ext = check_photo_upload(getattr(upload, "content_type", None), upload.size)
            meta = validate_photo_meta({k: (request.data.get(k) or None) for k in ("caption", "offer_id") if k in request.data})
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, eid, _ = _context(cursor, str(address_id), "photo")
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
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action="establishment.photo_add",
                         entity_id=str(address_id), before=None, after=photo)
        return Response(photo, status=status.HTTP_201_CREATED)


class AddressPhotoDetailView(APIView):
    permission_classes = [IsAddressBackofficeUser]

    def put(self, request, address_id, photo_id):
        try:
            fields = validate_photo_meta(request.data)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic(), connection.cursor() as cursor:
            err, eid, _ = _context(cursor, str(address_id))
            if err:
                return err
            try:
                ok = fiche.update_photo(cursor, eid, str(photo_id), fields)
            except EstablishmentValidationError as exc:
                return _bad(exc)
            if not ok:
                return Response({"detail": "Photo introuvable."}, status=404)
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action="establishment.photo_update",
                         entity_id=str(address_id), before=None, after={"photo_id": str(photo_id), **fields})
        return Response({"ok": True})

    def delete(self, request, address_id, photo_id):
        with transaction.atomic(), connection.cursor() as cursor:
            err, eid, _ = _context(cursor, str(address_id))
            if err:
                return err
            path = fiche.delete_photo(cursor, eid, str(photo_id))
            if path is False:
                return Response({"detail": "Photo introuvable."}, status=404)
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action="establishment.photo_delete",
                         entity_id=str(address_id), before={"photo_id": str(photo_id)}, after=None)
        if path:
            fiche.storage_delete(path)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReviewModerationView(APIView):
    """Masquer ou republier un avis (signale ou non)."""
    permission_classes = [IsAddressBackofficeUser]

    def patch(self, request, review_id):
        new_status = request.data.get("status")
        if new_status not in ("published", "hidden"):
            return Response({"detail": "Statut : published ou hidden.", "field": "status"}, status=400)
        reason = request.data.get("reason")
        if reason is not None and (not isinstance(reason, str) or len(reason) > 300):
            return Response({"detail": "Motif trop long (300 caractères).", "field": "reason"}, status=400)
        with transaction.atomic(), connection.cursor() as cursor:
            row = fiche.set_review_status(cursor, str(review_id), new_status, reason)
            if row is None:
                return Response({"detail": "Avis introuvable."}, status=404)
            insert_audit(cursor, actor_id=request.backoffice_identity["user_id"], action=f"review.{new_status}",
                         entity_id=str(review_id), before=None, after=fiche.audit_json(row))
        return Response(row)
