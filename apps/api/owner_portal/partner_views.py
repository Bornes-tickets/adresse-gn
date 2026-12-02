"""API partenaire en lecture seule (cle API) : adresses, statistiques et avis du proprietaire de la cle.

GET /api/v1/partner/addresses/
GET /api/v1/partner/statistics/?days=30|90
GET /api/v1/partner/addresses/<numero>/reviews/"""
from __future__ import annotations

from django.db import connection
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from addresses import fiche
from addresses.establishments import resolve_address_capabilities
from entitlements import VERIFIED_BADGE

from .api_keys import ApiKeyAuthentication, log_usage
from .statistics import owner_statistics


class _PartnerView(APIView):
    authentication_classes = [ApiKeyAuthentication]
    permission_classes = [IsAuthenticated]
    endpoint = ""

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        user = getattr(request, "user", None)
        key_id = getattr(user, "key_id", None)
        if key_id:
            try:
                log_usage(key_id, f"{request.method} {self.endpoint}", response.status_code)
            except Exception:  # la journalisation ne doit jamais casser la reponse
                pass
        return response


class PartnerAddressesView(_PartnerView):
    endpoint = "addresses"

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT a.id::text, COALESCE(b.public_number, ''), COALESCE(NULLIF(e.business_name, ''), NULLIF(a.name, '')),
                       a.category, a.status, e.rating_avg, COALESCE(e.rating_count, 0)
                FROM public.addresses a
                LEFT JOIN public.beacons b ON b.id = a.beacon_id
                LEFT JOIN public.establishments e ON e.address_id = a.id
                WHERE a.owner_id = %s AND a.beacon_id IS NOT NULL
                ORDER BY a.created_at DESC
                """,
                [request.user.id],
            )
            rows = cursor.fetchall()
            items = [
                {
                    "number": r[1], "name": r[2], "category": r[3], "status": r[4],
                    "rating_avg": float(r[5]) if r[5] is not None else None, "rating_count": int(r[6]),
                    "verified": VERIFIED_BADGE in resolve_address_capabilities(cursor, r[0]),
                }
                for r in rows
            ]
        return Response({"count": len(items), "items": items})


class PartnerStatisticsView(_PartnerView):
    endpoint = "statistics"

    def get(self, request):
        try:
            days = int(request.query_params.get("days") or 30)
        except ValueError:
            days = 30
        stats = owner_statistics(request.user.id, days)
        stats.pop("can_export", None)
        return Response(stats)


class PartnerReviewsView(_PartnerView):
    endpoint = "reviews"

    def get(self, request, number):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT e.id::text FROM public.addresses a JOIN public.beacons b ON b.id = a.beacon_id "
                "JOIN public.establishments e ON e.address_id = a.id WHERE a.owner_id = %s AND b.public_number = %s",
                [request.user.id, number.upper()],
            )
            row = cursor.fetchone()
            if not row:
                return Response({"detail": "Adresse ou fiche introuvable."}, status=404)
            reviews = fiche.list_reviews(cursor, row[0], limit=100)
        return Response({"count": len(reviews), "items": reviews})
