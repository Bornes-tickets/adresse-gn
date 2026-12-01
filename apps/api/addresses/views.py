from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .claims import (
    ClaimStorageError,
    create_address_claim,
    get_claim_context,
)
from .favorites import (
    get_favorite_state,
    toggle_favorite,
)
from .reporting import (
    create_address_report,
)
from .serializers import (
    AddressClaimSerializer,
    AddressReportSerializer,
    AddressSearchSerializer,
    RouteLogSerializer,
)
from .places import search_places
from .services import (
    client_ip,
    get_address_detail,
    log_route_launch,
    search_address,
)


class AddressSearchView(APIView):
    authentication_classes = []
    permission_classes = []

    @extend_schema(
        tags=["Addresses"],
        request=AddressSearchSerializer,
        description=(
            "Recherche une Adresse GN à partir "
            "de son numéro public."
        ),
    )
    def post(self, request):
        serializer = AddressSearchSerializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        try:
            result = search_address(
                raw_number=(
                    serializer.validated_data[
                        "number"
                    ]
                ),
                ip=client_ip(request),
            )
        except Exception:
            return Response(
                {
                    "status": "error",
                    "beacon_id": None,
                    "result": None,
                    "message": (
                        "Une erreur interne "
                        "est survenue."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        http_status = status.HTTP_200_OK

        if result["status"] == "invalid":
            http_status = (
                status.HTTP_400_BAD_REQUEST
            )

        elif result["status"] == "rate_limited":
            http_status = (
                status.HTTP_429_TOO_MANY_REQUESTS
            )

        return Response(
            result,
            status=http_status,
        )


class AddressDetailView(APIView):
    authentication_classes = []
    permission_classes = []

    @extend_schema(
        tags=["Addresses"],
        description=(
            "Retourne la fiche publique "
            "d'une Adresse GN sans créer "
            "une nouvelle recherche."
        ),
    )
    def get(self, request, number):
        try:
            result = get_address_detail(
                raw_number=number,
            )
        except Exception:
            return Response(
                {
                    "status": "error",
                    "beacon_id": None,
                    "result": None,
                    "message": (
                        "Une erreur interne "
                        "est survenue."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            result,
            status=status.HTTP_200_OK,
        )


class RouteLogView(APIView):
    # L'itinéraire reste public.
    #
    # Si un Bearer token Supabase est présent,
    # l'utilisateur est néanmoins identifié.
    permission_classes = []

    @extend_schema(
        tags=["Addresses"],
        request=RouteLogSerializer,
        description=(
            "Journalise le lancement d'un itinéraire "
            "Google Maps ou Waze pour une Adresse GN."
        ),
    )
    def post(self, request, number):
        serializer = RouteLogSerializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        user_id = getattr(
            request.user,
            "id",
            None,
        )

        try:
            result = log_route_launch(
                raw_number=number,
                provider=(
                    serializer.validated_data[
                        "provider"
                    ]
                ),
                user_id=user_id,
            )
        except Exception:
            return Response(
                {
                    "ok": False,
                    "status": "error",
                    "message": (
                        "La journalisation de "
                        "l'itinéraire a échoué."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            result,
            status=status.HTTP_201_CREATED,
        )


class AddressReportView(APIView):
    permission_classes = [
        IsAuthenticated,
    ]

    @extend_schema(
        tags=["Addresses"],
        request=AddressReportSerializer,
        description=(
            "Crée un signalement authentifié "
            "sur une Adresse GN."
        ),
    )
    def post(self, request, number):
        serializer = AddressReportSerializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        user_id = getattr(
            request.user,
            "id",
            None,
        )

        if not user_id:
            return Response(
                {
                    "ok": False,
                    "status": "unauthenticated",
                    "report_id": None,
                    "message": (
                        "Authentification requise."
                    ),
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            result = create_address_report(
                raw_number=number,
                reporter_id=user_id,
                reason=(
                    serializer.validated_data[
                        "reason"
                    ]
                ),
                description=(
                    serializer.validated_data.get(
                        "description"
                    )
                ),
            )
        except Exception:
            return Response(
                {
                    "ok": False,
                    "status": "error",
                    "report_id": None,
                    "message": (
                        "Le signalement n'a pas "
                        "pu être enregistré."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        if result["status"] == "profile_missing":
            return Response(
                result,
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            result,
            status=status.HTTP_201_CREATED,
        )

class AddressFavoriteView(APIView):
    permission_classes = [
        IsAuthenticated,
    ]

    @extend_schema(
        tags=["Addresses"],
        description=(
            "Retourne l'état Favori de "
            "l'Adresse GN pour l'utilisateur connecté."
        ),
    )
    def get(self, request, number):
        user_id = getattr(
            request.user,
            "id",
            None,
        )

        if not user_id:
            return Response(
                {
                    "ok": False,
                    "status": "unauthenticated",
                    "favorited": False,
                    "favorite_id": None,
                    "message": (
                        "Authentification requise."
                    ),
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            result = get_favorite_state(
                raw_number=number,
                user_id=user_id,
            )
        except Exception:
            return Response(
                {
                    "ok": False,
                    "status": "error",
                    "favorited": False,
                    "favorite_id": None,
                    "message": (
                        "Impossible de charger "
                        "l'état du favori."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            result,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=["Addresses"],
        request=None,
        description=(
            "Ajoute ou retire l'Adresse GN "
            "des favoris de l'utilisateur connecté."
        ),
    )
    def post(self, request, number):
        user_id = getattr(
            request.user,
            "id",
            None,
        )

        if not user_id:
            return Response(
                {
                    "ok": False,
                    "status": "unauthenticated",
                    "favorited": False,
                    "favorite_id": None,
                    "message": (
                        "Authentification requise."
                    ),
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            result = toggle_favorite(
                raw_number=number,
                user_id=user_id,
            )
        except Exception:
            return Response(
                {
                    "ok": False,
                    "status": "error",
                    "favorited": False,
                    "favorite_id": None,
                    "message": (
                        "Impossible de modifier "
                        "ce favori."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        if result["status"] == "profile_missing":
            return Response(
                result,
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            result,
            status=status.HTTP_200_OK,
        )

class AddressClaimView(APIView):
    permission_classes = [
        IsAuthenticated,
    ]

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    @extend_schema(
        tags=["Addresses"],
        description=(
            "Retourne le contexte de réclamation "
            "de propriété pour l'utilisateur connecté."
        ),
    )
    def get(self, request, number):
        user_id = getattr(
            request.user,
            "id",
            None,
        )

        if not user_id:
            return Response(
                {
                    "ok": False,
                    "status": "unauthenticated",
                    "message": (
                        "Authentification requise."
                    ),
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            result = get_claim_context(
                raw_number=number,
                user_id=user_id,
            )
        except Exception:
            return Response(
                {
                    "ok": False,
                    "status": "error",
                    "message": (
                        "Impossible de charger "
                        "le contexte de réclamation."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            result,
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=["Addresses"],
        request=AddressClaimSerializer,
        description=(
            "Crée une demande authentifiée "
            "de réclamation d'une Adresse GN."
        ),
    )
    def post(self, request, number):
        user_id = getattr(
            request.user,
            "id",
            None,
        )

        if not user_id:
            return Response(
                {
                    "ok": False,
                    "status": "unauthenticated",
                    "claim_id": None,
                    "message": (
                        "Authentification requise."
                    ),
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = AddressClaimSerializer(
            data=request.data,
        )

        serializer.is_valid(
            raise_exception=True,
        )

        try:
            result = create_address_claim(
                raw_number=number,
                requester_id=user_id,
                explanation=(
                    serializer.validated_data[
                        "explanation"
                    ]
                ),
                evidence_file=(
                    serializer.validated_data.get(
                        "evidence_file"
                    )
                ),
            )

        except ClaimStorageError:
            return Response(
                {
                    "ok": False,
                    "status": "storage_error",
                    "claim_id": None,
                    "message": (
                        "Envoi de la pièce "
                        "justificative impossible."
                    ),
                },
                status=(
                    status.HTTP_503_SERVICE_UNAVAILABLE
                ),
            )

        except Exception:
            return Response(
                {
                    "ok": False,
                    "status": "error",
                    "claim_id": None,
                    "message": (
                        "La demande n'a pas "
                        "pu être enregistrée."
                    ),
                },
                status=(
                    status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        if result["status"] == "invalid":
            return Response(
                result,
                status=status.HTTP_400_BAD_REQUEST,
            )

        if result["status"] == "not_found":
            return Response(
                result,
                status=status.HTTP_404_NOT_FOUND,
            )

        if result["status"] in {
            "profile_missing",
            "already_mine",
            "already_owned",
            "pending_exists",
        }:
            return Response(
                result,
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            result,
            status=status.HTTP_201_CREATED,
        )


class PlaceSearchView(APIView):
    """Recherche de lieux publics par nom, categorie ou nom commercial (lecture seule)."""
    authentication_classes = []
    permission_classes = []

    @extend_schema(tags=["Addresses"], description="Recherche de lieux publics Adresse GN par nom.")
    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2 or len(q) > 60:
            return Response({"status": "invalid", "results": [], "message": "Saisissez entre 2 et 60 caracteres."},
                            status=status.HTTP_400_BAD_REQUEST)

        def _coord(name, limit):
            try:
                value = float(request.query_params.get(name))
            except (TypeError, ValueError):
                return None
            return value if abs(value) <= limit else None

        try:
            results = search_places(q, _coord("lat", 90), _coord("lng", 180))
        except Exception:
            return Response({"status": "error", "results": [], "message": "Une erreur interne est survenue."},
                            status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response({"status": "ok", "results": results})



# ---------------------------------------------------------------------------
# Fiche enrichie d'un lieu : tarifs, photos, avis
# ---------------------------------------------------------------------------
from django.db import connection as _fiche_connection, transaction as _fiche_transaction  # noqa: E402
from rest_framework.permissions import AllowAny as _AllowAny  # noqa: E402

from . import fiche as _fiche  # noqa: E402
from .establishment_rules import EstablishmentValidationError as _FicheError  # noqa: E402
from .fiche_rules import validate_review as _validate_review  # noqa: E402


def _viewer_id(request):
    uid = getattr(request.user, "id", None)
    return str(uid) if uid else None


class AddressFicheView(APIView):
    permission_classes = [_AllowAny]

    def get(self, request, number):
        from .services import normalize_address_number
        with _fiche_connection.cursor() as cursor:
            resolved = _fiche.resolve_public_address(cursor, normalize_address_number(number))
            if resolved is None:
                return Response({"detail": "Fiche introuvable."}, status=status.HTTP_404_NOT_FOUND)
            return Response(_fiche.public_fiche(cursor, resolved, _viewer_id(request)))


class AddressReviewView(APIView):
    """Noter un lieu : une note par personne (modifiable), publiee immediatement."""
    permission_classes = [IsAuthenticated]

    def _target(self, cursor, number):
        from .services import normalize_address_number
        return _fiche.resolve_public_address(cursor, normalize_address_number(number))

    def put(self, request, number):
        try:
            data = _validate_review(request.data)
        except _FicheError as exc:
            return Response({"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST)
        with _fiche_transaction.atomic(), _fiche_connection.cursor() as cursor:
            resolved = self._target(cursor, number)
            if resolved is None:
                return Response({"detail": "Fiche introuvable."}, status=status.HTTP_404_NOT_FOUND)
            viewer = _viewer_id(request)
            if _fiche.is_address_owner(cursor, resolved["address_id"], viewer):
                return Response({"detail": "Vous ne pouvez pas noter votre propre lieu."}, status=status.HTTP_403_FORBIDDEN)
            if _fiche.reviews_written_today(cursor, viewer) >= _fiche.REVIEWS_PER_DAY:
                return Response({"detail": "Trop d'avis aujourd'hui. Réessayez demain."}, status=status.HTTP_429_TOO_MANY_REQUESTS)
            review = _fiche.upsert_review(cursor, resolved["establishment_id"], viewer,
                                          data["rating"], data["comment"])
            return Response({"my_review": review, "rating": _fiche.rating_summary(cursor, resolved["establishment_id"])})

    def delete(self, request, number):
        with _fiche_transaction.atomic(), _fiche_connection.cursor() as cursor:
            resolved = self._target(cursor, number)
            if resolved is None or not _fiche.delete_my_review(cursor, resolved["establishment_id"], _viewer_id(request)):
                return Response({"detail": "Avis introuvable."}, status=status.HTTP_404_NOT_FOUND)
            return Response({"rating": _fiche.rating_summary(cursor, resolved["establishment_id"])})


class ReviewReportView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, review_id):
        reason = request.data.get("reason") if hasattr(request.data, "get") else None
        with _fiche_transaction.atomic(), _fiche_connection.cursor() as cursor:
            if not _fiche.report_review(cursor, str(review_id), _viewer_id(request),
                                        reason if isinstance(reason, str) else None):
                return Response({"detail": "Avis introuvable."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"ok": True})
