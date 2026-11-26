from django.db import connection, transaction
from rest_framework import status
from rest_framework.permissions import (
    IsAuthenticated,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from .addresses import (
    AddressBackofficeNotFound,
    AddressBackofficeValidationError,
    get_address_detail,
    list_addresses,
)
from addresses.establishment_rules import (
    EstablishmentPlanError,
    EstablishmentValidationError,
    ensure_plan_allows,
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
from .permissions import IsBackofficeUser


ADDRESS_BACKOFFICE_ROLES = {
    "supervisor",
    "admin",
    "super_admin",
}


class IsAddressBackofficeUser(
    IsBackofficeUser
):
    message = (
        "Accès refusé : consultation des "
        "adresses réservée aux superviseurs "
        "et administrateurs Adresse GN."
    )

    def has_permission(
        self,
        request,
        view,
    ):
        if not super().has_permission(
            request,
            view,
        ):
            return False

        identity = getattr(
            request,
            "backoffice_identity",
            None,
        )

        if not identity:
            return False

        return (
            identity.get("role")
            in ADDRESS_BACKOFFICE_ROLES
        )


class AddressListView(APIView):
    permission_classes = [
        IsAuthenticated,
        IsAddressBackofficeUser,
    ]

    def get(
        self,
        request,
    ):
        try:
            payload = list_addresses(
                page=(
                    request.query_params
                    .get(
                        "page",
                        1,
                    )
                ),

                page_size=(
                    request.query_params
                    .get(
                        "page_size",
                        20,
                    )
                ),

                visibility=(
                    request.query_params
                    .get(
                        "visibility"
                    )
                ),

                category=(
                    request.query_params
                    .get(
                        "category"
                    )
                ),

                verification=(
                    request.query_params
                    .get(
                        "verification"
                    )
                ),

                commune_id=(
                    request.query_params
                    .get(
                        "commune_id"
                    )
                ),

                district_id=(
                    request.query_params
                    .get(
                        "district_id"
                    )
                ),

                sector_id=(
                    request.query_params
                    .get(
                        "sector_id"
                    )
                ),

                status=(
                    request.query_params
                    .get(
                        "status"
                    )
                ),

                date_from=(
                    request.query_params
                    .get(
                        "from"
                    )
                ),

                date_to=(
                    request.query_params
                    .get(
                        "to"
                    )
                ),

                query=(
                    request.query_params
                    .get(
                        "q"
                    )
                ),
            )

        except (
            AddressBackofficeValidationError
        ) as exc:
            return Response(
                {
                    "detail": str(exc),
                },
                status=(
                    status.HTTP_400_BAD_REQUEST
                ),
            )

        return Response(
            payload,
            status=status.HTTP_200_OK,
        )


class AddressDetailView(APIView):
    permission_classes = [
        IsAuthenticated,
        IsAddressBackofficeUser,
    ]

    def get(
        self,
        request,
        address_id,
    ):
        try:
            payload = get_address_detail(
                address_id
            )

        except (
            AddressBackofficeNotFound
        ) as exc:
            return Response(
                {
                    "detail": str(exc),
                },
                status=(
                    status.HTTP_404_NOT_FOUND
                ),
            )

        except (
            AddressBackofficeValidationError
        ) as exc:
            return Response(
                {
                    "detail": str(exc),
                },
                status=(
                    status.HTTP_400_BAD_REQUEST
                ),
            )

        return Response(
            payload,
            status=status.HTTP_200_OK,
        )

class AddressEstablishmentView(APIView):
    """Fiche du lieu (nom commercial, telephone, horaires, description, image) saisie par l'administration."""
    permission_classes = [IsAddressBackofficeUser]

    def get(self, request, address_id):
        with connection.cursor() as cursor:
            kind = fetch_address_kind(cursor, str(address_id))
            if kind is None:
                return Response({"detail": "Adresse introuvable."}, status=status.HTTP_404_NOT_FOUND)
            return Response({
                "address": kind,
                "establishment": fetch_establishment(cursor, str(address_id)),
                **plan_rights(resolve_address_capabilities(cursor, str(address_id))),
            })

    def put(self, request, address_id):
        try:
            fields = validate_establishment_payload(request.data, require_name=False)
        except EstablishmentValidationError as exc:
            return Response({"detail": exc.message, "field": exc.field}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic(), connection.cursor() as cursor:
            kind = fetch_address_kind(cursor, str(address_id), for_update=True)
            if kind is None:
                return Response({"detail": "Adresse introuvable."}, status=status.HTTP_404_NOT_FOUND)
            if kind["category"] == "habitation":
                return Response(
                    {"detail": "Une habitation n'a pas de fiche de lieu : changez d'abord sa catégorie."},
                    status=status.HTTP_409_CONFLICT,
                )
            capabilities = resolve_address_capabilities(cursor, str(address_id))
            try:
                ensure_plan_allows(fields, capabilities)
            except EstablishmentPlanError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
            if fetch_establishment(cursor, str(address_id)) is None and "business_name" not in fields:
                return Response(
                    {"detail": "Le nom du lieu est obligatoire pour créer la fiche.", "field": "business_name"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            before, after = save_establishment(cursor, str(address_id), fields)
            insert_audit(
                cursor,
                actor_id=request.backoffice_identity["user_id"],
                action="establishment.admin_save",
                entity_id=str(address_id),
                before=before,
                after=after,
            )
        return Response({"address": kind, "establishment": after, **plan_rights(capabilities)})
