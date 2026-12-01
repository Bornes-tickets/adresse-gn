"""Fiche du lieu geree par le proprietaire : tarifs/offres et photos, selon son forfait.

Pro Basic : jusqu'a 10 offres et 10 photos. Pro Plus : sans ce plafond.
Le proprietaire n'agit que sur ses propres adresses ; les droits viennent du forfait achete."""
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
    fiche_limits,
    plan_rights,
)
from addresses.establishments import fetch_address_kind, fetch_establishment, insert_audit
from addresses.fiche_rules import MAX_PHOTOS, check_photo_upload, validate_offer, validate_photo_meta

from entitlements import REVIEW_REPLY, VERIFIED_BADGE

from .services import OwnerAddressAccessError, get_owner_address_capabilities


def _bad(exc: EstablishmentValidationError) -> Response:
    return Response({"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST)


def _user_id(request):
    return getattr(request.user, "id", None)


def _owner_context(request, address_id: str, creating: str | None = None):
    """(erreur|None, establishment_id, capacites). Adresse du proprietaire, fiche existante, forfait avec fiche."""
    try:
        resolved = get_owner_address_capabilities(user_id=_user_id(request), address_id=address_id, allow_team=True)
    except OwnerAddressAccessError as exc:
        return Response({"detail": str(exc)}, status=403), None, None
    caps = resolved["effective_capabilities"]
    with connection.cursor() as cursor:
        kind = fetch_address_kind(cursor, address_id, for_update=True)
        if kind is None:
            return Response({"detail": "Cette adresse ne vous appartient pas."}, status=403), None, None
        if kind["category"] == "habitation":
            return Response({"detail": "Une habitation n'a pas de fiche de lieu."}, status=409), None, None
        est = fetch_establishment(cursor, address_id)
        if est is None:
            return Response({"detail": "Créez d'abord la fiche du lieu (nom obligatoire)."}, status=409), None, None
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


class OwnerFicheView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, address_id):
        try:
            resolved = get_owner_address_capabilities(user_id=_user_id(request), address_id=str(address_id), allow_team=True)
        except OwnerAddressAccessError as exc:
            return Response({"detail": str(exc)}, status=403)
        caps = resolved["effective_capabilities"]
        with connection.cursor() as cursor:
            kind = fetch_address_kind(cursor, str(address_id))
            if kind is None:
                return Response({"detail": "Adresse introuvable."}, status=404)
            est = fetch_establishment(cursor, str(address_id))
            data = {"address": kind, "establishment": est, **plan_rights(caps), **fiche_limits(caps)}
            if est:
                eid = est["id"]
                data["offers"] = fiche.list_offers(cursor, eid, include_inactive=True)
                data["photos"] = fiche.list_photos(cursor, eid)
                data["rating"] = fiche.rating_summary(cursor, eid)
                data["reviews"] = fiche.list_reviews(cursor, eid, limit=100)
            data["can_reply_reviews"] = REVIEW_REPLY in caps
            data["verified"] = VERIFIED_BADGE in caps
            return Response(data)


class OwnerOffersView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, address_id):
        try:
            fields = validate_offer(request.data)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic():
            err, eid, _ = _owner_context(request, str(address_id), "offer")
            if err:
                return err
            with connection.cursor() as cursor:
                try:
                    created = fiche.create_offer(cursor, eid, fields)
                except EstablishmentValidationError as exc:
                    return _bad(exc)
                insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_offer_create",
                             entity_id=str(address_id), before=None, after=created)
        return Response(created, status=status.HTTP_201_CREATED)


class OwnerOfferDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, address_id, offer_id):
        try:
            fields = validate_offer(request.data, partial=True)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic():
            err, eid, _ = _owner_context(request, str(address_id))
            if err:
                return err
            with connection.cursor() as cursor:
                before, after = fiche.update_offer(cursor, eid, str(offer_id), fields)
                if after is None:
                    return Response({"detail": "Type introuvable."}, status=404)
                insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_offer_update",
                             entity_id=str(address_id), before=before, after=after)
        return Response(after)

    def delete(self, request, address_id, offer_id):
        with transaction.atomic():
            err, eid, _ = _owner_context(request, str(address_id))
            if err:
                return err
            with connection.cursor() as cursor:
                before = fiche.delete_offer(cursor, eid, str(offer_id))
                if before is None:
                    return Response({"detail": "Type introuvable."}, status=404)
                insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_offer_delete",
                             entity_id=str(address_id), before=before, after=None)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OwnerPhotosView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, address_id):
        upload = request.FILES.get("file")
        if upload is None:
            return Response({"detail": "Aucune image reçue.", "field": "file"}, status=400)
        try:
            ext = check_photo_upload(getattr(upload, "content_type", None), upload.size)
            meta = validate_photo_meta({k: (request.data.get(k) or None) for k in ("caption", "offer_id") if k in request.data})
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic():
            err, eid, _ = _owner_context(request, str(address_id), "photo")
            if err:
                return err
            with connection.cursor() as cursor:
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
                insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_photo_add",
                             entity_id=str(address_id), before=None, after=photo)
        return Response(photo, status=status.HTTP_201_CREATED)


class OwnerPhotoDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def put(self, request, address_id, photo_id):
        try:
            fields = validate_photo_meta(request.data)
        except EstablishmentValidationError as exc:
            return _bad(exc)
        with transaction.atomic():
            err, eid, _ = _owner_context(request, str(address_id))
            if err:
                return err
            with connection.cursor() as cursor:
                try:
                    ok = fiche.update_photo(cursor, eid, str(photo_id), fields)
                except EstablishmentValidationError as exc:
                    return _bad(exc)
                if not ok:
                    return Response({"detail": "Photo introuvable."}, status=404)
                insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_photo_update",
                             entity_id=str(address_id), before=None, after={"photo_id": str(photo_id), **fields})
        return Response({"ok": True})

    def delete(self, request, address_id, photo_id):
        with transaction.atomic():
            err, eid, _ = _owner_context(request, str(address_id))
            if err:
                return err
            with connection.cursor() as cursor:
                path = fiche.delete_photo(cursor, eid, str(photo_id))
                if path is False:
                    return Response({"detail": "Photo introuvable."}, status=404)
                insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_photo_delete",
                             entity_id=str(address_id), before={"photo_id": str(photo_id)}, after=None)
        if path:
            fiche.storage_delete(path)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OwnerReviewReplyView(APIView):
    """Repondre a un avis publie sur son lieu (forfaits avec la capacite review_reply)."""
    permission_classes = [IsAuthenticated]

    def _apply(self, request, address_id, review_id, reply):
        try:
            resolved = get_owner_address_capabilities(user_id=_user_id(request), address_id=str(address_id), allow_team=True)
        except OwnerAddressAccessError as exc:
            return Response({"detail": str(exc)}, status=403)
        if REVIEW_REPLY not in resolved["effective_capabilities"]:
            return Response({"detail": "Répondre aux avis est inclus dans le forfait Pro Plus."}, status=403)
        with transaction.atomic(), connection.cursor() as cursor:
            est = fetch_establishment(cursor, str(address_id))
            if est is None:
                return Response({"detail": "Fiche introuvable."}, status=404)
            if not fiche.set_owner_reply(cursor, est["id"], str(review_id), reply):
                return Response({"detail": "Avis introuvable."}, status=404)
            insert_audit(cursor, actor_id=_user_id(request), action="establishment.owner_review_reply",
                         entity_id=str(address_id), before=None, after={"review_id": str(review_id), "reply": reply})
        return Response({"ok": True, "owner_reply": reply})

    def put(self, request, address_id, review_id):
        reply = str((request.data or {}).get("reply") or "").strip()
        if not reply or len(reply) > 1000:
            return Response({"detail": "La réponse doit faire entre 1 et 1000 caractères.", "field": "reply"}, status=400)
        return self._apply(request, address_id, review_id, reply)

    def delete(self, request, address_id, review_id):
        return self._apply(request, address_id, review_id, None)


class OwnerStatisticsView(APIView):
    """Statistiques de consultation ; `?format=csv` (forfaits avec statistiques avancees) pour l'export."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.http import HttpResponse

        from .statistics import owner_statistics, statistics_csv

        try:
            days = int(request.query_params.get("days") or 30)
        except ValueError:
            days = 30
        stats = owner_statistics(str(_user_id(request)), days)
        if request.query_params.get("export") == "csv":
            if not stats["can_export"]:
                return Response({"detail": "L'export est inclus dans le forfait Pro Plus."}, status=403)
            response = HttpResponse(statistics_csv(stats), content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="statistiques-{stats["window_days"]}j.csv"'
            return response
        return Response(stats)
