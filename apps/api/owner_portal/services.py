import json
import re
from datetime import timedelta
from typing import Any

from addresses.establishment_rules import (
    MEDIA_FIELDS,
    PROFILE_FIELDS,
    EstablishmentValidationError,
)
from addresses.establishments import (
    fetch_address_kind,
    fetch_establishment,
    insert_audit,
    save_establishment,
)
from addresses.numbering import (
    BEACON_REGEX,
    normalize_address_number,
)

from django.db import (
    connection,
    transaction,
)
from django.utils import timezone

from entitlements import (
    BUSINESS_MEDIA_HOURS,
    BUSINESS_PROFILE,
    DETAILED_ACCESS_NOTE,
    capabilities_from_order_items,
    effective_address_capabilities,
    has_capability,
)


class OwnerAddressAccessError(Exception):
    pass


class OwnerAddressStateError(Exception):
    pass


class OwnerCapabilityDeniedError(Exception):
    pass


def _clean_optional(
    value: str | None,
) -> str | None:
    if value is None:
        return None

    cleaned = value.strip()

    return cleaned or None


def _series_30_days(
    rows: list[tuple],
) -> dict[str, list[dict[str, Any]]]:
    today = timezone.localdate()

    start_day = (
        today
        - timedelta(days=29)
    )

    buckets: dict[
        str,
        dict[str, int]
    ] = {}

    for beacon_id, day, count in rows:
        key = str(beacon_id)

        if key not in buckets:
            buckets[key] = {}

        buckets[key][
            day.isoformat()
        ] = int(count)

    result: dict[
        str,
        list[dict[str, Any]]
    ] = {}

    for beacon_id, values in buckets.items():
        result[beacon_id] = [
            {
                "day": (
                    start_day
                    + timedelta(days=index)
                ).isoformat(),
                "count": values.get(
                    (
                        start_day
                        + timedelta(days=index)
                    ).isoformat(),
                    0,
                ),
            }
            for index in range(30)
        ]

    return result


def _empty_series() -> list[dict[str, Any]]:
    today = timezone.localdate()

    start_day = (
        today
        - timedelta(days=29)
    )

    return [
        {
            "day": (
                start_day
                + timedelta(days=index)
            ).isoformat(),
            "count": 0,
        }
        for index in range(30)
    ]


def list_owner_beacons(
    user_id: str,
) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                a.id,
                a.beacon_id,
                b.public_number,
                a.name,
                a.category,
                a.visibility,
                a.verification_level,
                a.status,
                a.access_point_note,
                e.id,
                o.id,
                o.items
            FROM public.addresses a
            LEFT JOIN public.beacons b
                ON b.id = a.beacon_id
            LEFT JOIN public.establishments e
                ON e.address_id = a.id
            LEFT JOIN LATERAL (
                SELECT
                    ord.id,
                    ord.items
                FROM public.orders ord
                WHERE
                    ord.customer_id = a.owner_id
                    AND ord.beacon_id = a.beacon_id
                    AND ord.status = 'paid'
                ORDER BY
                    ord.created_at DESC
                LIMIT 1
            ) o
                ON TRUE
            WHERE a.owner_id = %s
            ORDER BY a.created_at DESC
            """,
            [
                user_id,
            ],
        )

        addresses = cursor.fetchall()

    beacon_ids = [
        str(row[1])
        for row in addresses
        if row[1] is not None
    ]

    daily_rows: list[tuple] = []

    if beacon_ids:
        placeholders = ",".join(
            ["%s"] * len(beacon_ids)
        )

        since = (
            timezone.now()
            - timedelta(days=30)
        )

        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT
                    beacon_id_found,
                    created_at::date,
                    COUNT(*)
                FROM public.search_logs
                WHERE
                    beacon_id_found IN (
                        {placeholders}
                    )
                    AND created_at >= %s
                GROUP BY
                    beacon_id_found,
                    created_at::date
                ORDER BY
                    beacon_id_found,
                    created_at::date
                """,
                [
                    *beacon_ids,
                    since,
                ],
            )

            daily_rows = (
                cursor.fetchall()
            )

    series_by_beacon = (
        _series_30_days(
            daily_rows
        )
    )

    result = []

    for row in addresses:
        (
            address_id,
            beacon_id,
            public_number,
            name,
            category,
            visibility,
            verification_level,
            status,
            access_point_note,
            establishment_id,
            paid_order_id,
            paid_order_items,
        ) = row

        beacon_key = (
            str(beacon_id)
            if beacon_id
            else ""
        )

        searches = (
            series_by_beacon.get(
                beacon_key,
                _empty_series(),
            )
        )

        capabilities = (
            effective_address_capabilities(
                address_status=str(
                    status
                ),
                has_paid_order=(
                    paid_order_id is not None
                ),
                order_items=paid_order_items,
            )
        )

        result.append(
            {
                "address_id": str(
                    address_id
                ),
                "beacon_id": (
                    str(beacon_id)
                    if beacon_id
                    else None
                ),
                "public_number": (
                    public_number
                    or "—"
                ),
                "name": name,
                "category": category,
                "visibility": visibility,
                "verification_level": (
                    verification_level
                ),
                "status": status,
                "access_point_note": (
                    access_point_note
                ),
                "establishment_id": (
                    str(establishment_id)
                    if establishment_id
                    else None
                ),
                "effective_capabilities": (
                    capabilities
                ),
                "searches_30d": searches,
            }
        )

    return result


def _lock_owned_address(
    *,
    user_id: str,
    address_id: str,
) -> tuple:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                beacon_id,
                owner_id,
                name,
                category,
                visibility,
                status,
                access_point_note
            FROM public.addresses
            WHERE
                id = %s
                AND owner_id = %s
            FOR UPDATE
            """,
            [
                address_id,
                user_id,
            ],
        )

        row = cursor.fetchone()

    if row is None:
        raise OwnerAddressAccessError(
            "Cette adresse ne vous appartient pas."
        )

    return row


def get_owner_address_capabilities(
    *,
    user_id: str,
    address_id: str,
    allow_team: bool = False,
) -> dict[str, Any]:
    """
    Resolve effective capabilities for one owned address.
    `allow_team` : un membre d'equipe actif du proprietaire est aussi accepte (gestion de la fiche seulement).

    Authority order:
      1. address ownership,
      2. latest paid order snapshot bound to the beacon,
      3. conservative legacy baseline when no snapshot exists,
      4. address lifecycle state.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                a.id,
                a.status,
                a.beacon_id,
                o.id,
                o.items
            FROM public.addresses a
            LEFT JOIN LATERAL (
                SELECT
                    ord.id,
                    ord.items
                FROM public.orders ord
                WHERE
                    ord.customer_id = a.owner_id
                    AND ord.beacon_id = a.beacon_id
                    AND ord.status = 'paid'
                ORDER BY
                    ord.created_at DESC
                LIMIT 1
            ) o
                ON TRUE
            WHERE
                a.id = %s
                AND (
                    a.owner_id = %s
                    OR (
                        %s
                        AND EXISTS (
                            SELECT 1 FROM public.owner_team_members t
                            WHERE t.owner_id = a.owner_id
                              AND t.member_id = %s
                              AND t.status = 'active'
                        )
                    )
                )
            LIMIT 1
            """,
            [
                address_id,
                user_id,
                allow_team,
                user_id,
            ],
        )

        row = cursor.fetchone()

    if row is None:
        raise OwnerAddressAccessError(
            "Cette adresse ne vous appartient pas."
        )

    (
        resolved_address_id,
        address_status,
        beacon_id,
        paid_order_id,
        paid_order_items,
    ) = row

    effective = (
        effective_address_capabilities(
            address_status=str(
                address_status
            ),
            has_paid_order=(
                paid_order_id is not None
            ),
            order_items=paid_order_items,
        )
    )

    snapshot_capabilities = (
        capabilities_from_order_items(
            paid_order_items
        )
        if paid_order_id is not None
        else []
    )

    if paid_order_id is None:
        source = "legacy_baseline"
    elif snapshot_capabilities:
        source = "order_snapshot"
    else:
        source = (
            "legacy_order_without_snapshot"
        )

    return {
        "address_id": str(
            resolved_address_id
        ),
        "beacon_id": (
            str(beacon_id)
            if beacon_id is not None
            else None
        ),
        "address_status": str(
            address_status
        ),
        "source": source,
        "paid_order_id": (
            str(paid_order_id)
            if paid_order_id is not None
            else None
        ),
        "effective_capabilities": (
            effective
        ),
    }


def require_owner_address_capability(
    *,
    user_id: str,
    address_id: str,
    capability: str,
) -> dict[str, Any]:
    resolved = (
        get_owner_address_capabilities(
            user_id=user_id,
            address_id=address_id,
        )
    )

    if not has_capability(
        resolved[
            "effective_capabilities"
        ],
        capability,
    ):
        raise OwnerCapabilityDeniedError(
            "Cette fonctionnalité n'est pas disponible "
            "pour cette adresse."
        )

    return resolved


@transaction.atomic
def update_owner_beacon(
    *,
    user_id: str,
    address_id: str,
    name: str | None,
    category: str,
    visibility: str,
    access_point_note: str | None,
    access_point_note_provided: bool = True,
) -> dict[str, Any]:
    address = _lock_owned_address(
        user_id=user_id,
        address_id=address_id,
    )

    current_visibility = str(
        address[5]
    )

    current_status = str(
        address[6]
    )

    current_access_point_note = (
        _clean_optional(
            address[7]
        )
    )

    requested_access_point_note = (
        current_access_point_note
    )

    if access_point_note_provided:
        requested_access_point_note = (
            _clean_optional(
                access_point_note
            )
        )

    requested_visibility = str(
        visibility
    )

    if current_status != "active":
        raise OwnerAddressStateError(
            "Seule une adresse active peut être modifiée."
        )

    if current_visibility not in {
        "private",
        "public",
    }:
        raise OwnerAddressStateError(
            "Visibilité actuelle incohérente."
        )

    if requested_visibility not in {
        "private",
        "public",
    }:
        raise OwnerAddressStateError(
            "Visibilité demandée invalide."
        )

    # --------------------------------------------------------
    # Frontière de publication
    #
    # Un propriétaire peut retirer volontairement une adresse
    # déjà publique, mais ne peut jamais promouvoir lui-même
    # une adresse privée vers public.
    #
    # La publication canonique reste exclusivement gérée par
    # publish_physical_address(), après validation back-office.
    # --------------------------------------------------------

    if (
        current_visibility == "private"
        and requested_visibility == "public"
    ):
        raise OwnerAddressStateError(
            "La publication d'une Adresse GN doit être "
            "validée par le back-office."
        )

    if (
        access_point_note_provided
        and requested_access_point_note
        != current_access_point_note
    ):
        require_owner_address_capability(
            user_id=user_id,
            address_id=address_id,
            capability=DETAILED_ACCESS_NOTE,
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.addresses
            SET
                name = %s,
                category = %s,
                visibility = %s,
                access_point_note = %s
            WHERE
                id = %s
                AND owner_id = %s
                AND status = 'active'
                AND visibility = %s
            """,
            [
                _clean_optional(name),
                category,
                requested_visibility,
                requested_access_point_note,
                address_id,
                user_id,
                current_visibility,
            ],
        )

        if cursor.rowcount != 1:
            raise OwnerAddressStateError(
                "L'adresse a été modifiée concurremment."
            )

        # ----------------------------------------------------
        # Retrait volontaire de publication.
        # ----------------------------------------------------

        if (
            current_visibility == "public"
            and requested_visibility == "private"
        ):
            cursor.execute(
                """
                INSERT INTO public.audit_logs (
                    actor_id,
                    action,
                    entity,
                    entity_id,
                    before,
                    after
                )
                VALUES (
                    %s,
                    'address.unpublish.v1',
                    'addresses',
                    %s,
                    %s::jsonb,
                    %s::jsonb
                )
                """,
                [
                    user_id,
                    address_id,
                    json.dumps(
                        {
                            "visibility": "public",
                            "status": "active",
                        }
                    ),
                    json.dumps(
                        {
                            "visibility": "private",
                            "status": "active",
                        }
                    ),
                ],
            )

    return {
        "ok": True,
        "status": "updated",
        "visibility": requested_visibility,
        "message": (
            "Balise mise à jour."
        ),
    }


@transaction.atomic
def suspend_owner_beacon(
    *,
    user_id: str,
    address_id: str,
) -> dict[str, Any]:
    address = _lock_owned_address(
        user_id=user_id,
        address_id=address_id,
    )

    beacon_id = address[1]

    current_visibility = str(
        address[5]
    )

    current_status = str(
        address[6]
    )

    if current_status == "suspended":
        return {
            "ok": True,
            "status": "suspended",
            "idempotent": True,
            "message": (
                "Balise déjà suspendue."
            ),
        }

    if current_status != "active":
        raise OwnerAddressStateError(
            "Seule une adresse active peut être suspendue."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.addresses
            SET status = 'suspended'
            WHERE
                id = %s
                AND owner_id = %s
                AND status = 'active'
            """,
            [
                address_id,
                user_id,
            ],
        )

        if cursor.rowcount != 1:
            raise OwnerAddressStateError(
                "La suspension a été modifiée concurremment."
            )

        cursor.execute(
            """
            INSERT INTO public.audit_logs (
                actor_id,
                action,
                entity,
                entity_id,
                before,
                after
            )
            VALUES (
                %s,
                'address.suspend.v1',
                'addresses',
                %s,
                %s::jsonb,
                %s::jsonb
            )
            """,
            [
                user_id,
                address_id,
                json.dumps(
                    {
                        "beacon_id": (
                            str(beacon_id)
                            if beacon_id
                            else None
                        ),
                        "visibility": current_visibility,
                        "status": "active",
                    }
                ),
                json.dumps(
                    {
                        "beacon_id": (
                            str(beacon_id)
                            if beacon_id
                            else None
                        ),
                        "visibility": current_visibility,
                        "status": "suspended",
                    }
                ),
            ],
        )

    return {
        "ok": True,
        "status": "suspended",
        "idempotent": False,
        "message": (
            "Balise suspendue."
        ),
    }


@transaction.atomic
def create_owner_moving_report(
    *,
    user_id: str,
    address_id: str,
    description: str | None,
) -> dict[str, Any]:
    address = _lock_owned_address(
        user_id=user_id,
        address_id=address_id,
    )

    beacon_id = address[1]

    if beacon_id is None:
        raise OwnerAddressAccessError(
            "Cette adresse n'est rattachée à aucune balise."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO public.reports
                (
                    beacon_id,
                    reporter_id,
                    reason,
                    description
                )
            VALUES
                (
                    %s,
                    %s,
                    'moving',
                    %s
                )
            RETURNING
                id,
                status,
                created_at
            """,
            [
                beacon_id,
                user_id,
                _clean_optional(
                    description
                ),
            ],
        )

        created = cursor.fetchone()

    return {
        "ok": True,
        "status": "created",
        "report_id": str(
            created[0]
        ),
        "report_status": (
            created[1]
        ),
        "created_at": (
            created[2].isoformat()
            if created[2]
            else None
        ),
        "message": (
            "Déménagement signalé : "
            "notre équipe vous contactera."
        ),
    }

def get_owner_dashboard(
    user_id: str,
) -> dict[str, Any]:
    """
    Reconstruit exactement le tableau de bord historique
    du portail propriétaire.

    Sécurité :
    - l'identifiant utilisateur provient exclusivement du JWT ;
    - seules les adresses dont owner_id = user_id sont prises en compte ;
    - search_logs et route_logs sont limités aux balises possédées.
    """

    # --------------------------------------------------------
    # Balises possédées
    # --------------------------------------------------------

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                a.beacon_id,
                COALESCE(
                    b.public_number,
                    '—'
                )
            FROM public.addresses a
            LEFT JOIN public.beacons b
                ON b.id = a.beacon_id
            WHERE a.owner_id = %s
            ORDER BY a.created_at DESC
            """,
            [
                user_id,
            ],
        )

        owned_rows = (
            cursor.fetchall()
        )

    beacon_count = len(
        owned_rows
    )

    beacon_ids = [
        str(row[0])
        for row in owned_rows
        if row[0] is not None
    ]

    number_by_beacon = {
        str(row[0]): row[1]
        for row in owned_rows
        if row[0] is not None
    }

    if not beacon_ids:
        return {
            "beaconCount": 0,
            "searches30d": 0,
            "routes30d": 0,
            "activities": [],
        }

    placeholders = ",".join(
        ["%s"] * len(beacon_ids)
    )

    since = (
        timezone.now()
        - timedelta(days=30)
    )

    # --------------------------------------------------------
    # Recherches des 30 derniers jours
    # --------------------------------------------------------

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM public.search_logs
            WHERE
                beacon_id_found IN (
                    {placeholders}
                )
                AND created_at >= %s
            """,
            [
                *beacon_ids,
                since,
            ],
        )

        searches_30d = int(
            cursor.fetchone()[0]
        )

        cursor.execute(
            f"""
            SELECT
                beacon_id_found,
                created_at
            FROM public.search_logs
            WHERE
                beacon_id_found IN (
                    {placeholders}
                )
                AND created_at >= %s
            ORDER BY created_at DESC
            LIMIT 3
            """,
            [
                *beacon_ids,
                since,
            ],
        )

        recent_searches = (
            cursor.fetchall()
        )

    # --------------------------------------------------------
    # Itinéraires des 30 derniers jours
    # --------------------------------------------------------

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM public.route_logs
            WHERE
                beacon_id IN (
                    {placeholders}
                )
                AND launched_at >= %s
            """,
            [
                *beacon_ids,
                since,
            ],
        )

        routes_30d = int(
            cursor.fetchone()[0]
        )

        cursor.execute(
            f"""
            SELECT
                beacon_id,
                provider,
                launched_at
            FROM public.route_logs
            WHERE
                beacon_id IN (
                    {placeholders}
                )
                AND launched_at >= %s
            ORDER BY launched_at DESC
            LIMIT 3
            """,
            [
                *beacon_ids,
                since,
            ],
        )

        recent_routes = (
            cursor.fetchall()
        )

    # --------------------------------------------------------
    # Dernières activités
    #
    # Comportement historique :
    # 1. prendre max 3 recherches ;
    # 2. prendre max 3 itinéraires ;
    # 3. fusionner ;
    # 4. trier par date décroissante ;
    # 5. conserver seulement les 3 plus récentes.
    # --------------------------------------------------------

    activities: list[
        dict[str, Any]
    ] = []

    for (
        beacon_id,
        created_at,
    ) in recent_searches:
        activities.append(
            {
                "label": "Recherche",
                "detail": (
                    number_by_beacon.get(
                        str(beacon_id),
                        "—",
                    )
                ),
                "at": created_at,
            }
        )

    for (
        beacon_id,
        provider,
        launched_at,
    ) in recent_routes:
        activities.append(
            {
                "label": (
                    "Itinéraire "
                    f"({provider or '—'})"
                ),
                "detail": (
                    number_by_beacon.get(
                        str(beacon_id),
                        "—",
                    )
                ),
                "at": launched_at,
            }
        )

    activities.sort(
        key=lambda item: item["at"],
        reverse=True,
    )

    activities = (
        activities[:3]
    )

    return {
        "beaconCount": beacon_count,
        "searches30d": searches_30d,
        "routes30d": routes_30d,
        "activities": [
            {
                "label": item["label"],
                "detail": item["detail"],
                "at": (
                    item["at"]
                    .isoformat()
                ),
            }
            for item in activities
        ],
    }



class OwnerFavoriteInputError(Exception):
    pass


class OwnerFavoriteConflictError(Exception):
    pass


class OwnerFavoriteNotFoundError(Exception):
    pass


def _normalize_favorite_number(
    raw_number: str,
) -> str:
    return normalize_address_number(
        raw_number
    )


def list_owner_favorites(
    user_id: str,
) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                f.id,
                f.alias,
                f.created_at,
                b.public_number,
                CASE
                    WHEN a.visibility = 'public'
                    THEN a.name
                    ELSE NULL
                END,
                a.category
            FROM public.favorites f
            LEFT JOIN public.beacons b
                ON b.id = f.beacon_id
            LEFT JOIN public.addresses a
                ON a.beacon_id = f.beacon_id
            WHERE f.user_id = %s
            ORDER BY f.created_at DESC
            """,
            [
                user_id,
            ],
        )

        rows = cursor.fetchall()

    return [
        {
            "id": str(row[0]),
            "alias": row[1],
            "created_at": (
                row[2].isoformat()
                if row[2]
                else None
            ),
            "public_number": (
                row[3]
                or "—"
            ),
            "name": row[4],
            "category": row[5],
        }
        for row in rows
    ]


@transaction.atomic
def create_owner_favorite(
    *,
    user_id: str,
    raw_number: str,
    alias: str | None,
) -> dict[str, Any]:
    number = (
        _normalize_favorite_number(
            raw_number
        )
    )

    if not BEACON_REGEX.fullmatch(
        number
    ):
        raise OwnerFavoriteInputError(
            "Numéro Adresse GN invalide."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT id
            FROM public.beacons
            WHERE public_number = %s
            LIMIT 1
            """,
            [
                number,
            ],
        )

        beacon = cursor.fetchone()

        if beacon is None:
            raise OwnerFavoriteNotFoundError(
                "Balise introuvable."
            )

        cursor.execute(
            """
            INSERT INTO public.favorites
                (
                    user_id,
                    beacon_id,
                    alias
                )
            VALUES
                (
                    %s,
                    %s,
                    %s
                )
            ON CONFLICT
                (user_id, beacon_id)
            DO NOTHING
            RETURNING
                id,
                created_at
            """,
            [
                user_id,
                beacon[0],
                _clean_optional(
                    alias
                ),
            ],
        )

        created = cursor.fetchone()

    if created is None:
        raise OwnerFavoriteConflictError(
            "Cette adresse est déjà dans vos favoris."
        )

    return {
        "ok": True,
        "status": "created",
        "favorite_id": str(
            created[0]
        ),
        "created_at": (
            created[1].isoformat()
            if created[1]
            else None
        ),
        "message": (
            "Favori enregistré."
        ),
    }


@transaction.atomic
def update_owner_favorite(
    *,
    user_id: str,
    favorite_id: str,
    alias: str | None,
) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.favorites
            SET alias = %s
            WHERE
                id = %s
                AND user_id = %s
            RETURNING id
            """,
            [
                _clean_optional(
                    alias
                ),
                favorite_id,
                user_id,
            ],
        )

        updated = cursor.fetchone()

    if updated is None:
        raise OwnerFavoriteNotFoundError(
            "Favori introuvable."
        )

    return {
        "ok": True,
        "status": "updated",
        "message": (
            "Alias mis à jour."
        ),
    }


@transaction.atomic
def delete_owner_favorite(
    *,
    user_id: str,
    favorite_id: str,
) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM public.favorites
            WHERE
                id = %s
                AND user_id = %s
            RETURNING id
            """,
            [
                favorite_id,
                user_id,
            ],
        )

        deleted = cursor.fetchone()

    if deleted is None:
        raise OwnerFavoriteNotFoundError(
            "Favori introuvable."
        )

    return {
        "ok": True,
        "status": "deleted",
        "message": (
            "Favori retiré."
        ),
    }



def _decode_order_json(
    value: Any,
) -> Any:
    """
    Tolère les anciennes valeurs jsonb qui peuvent elles-mêmes
    contenir une chaîne JSON sérialisée.
    """
    decoded = value

    for _ in range(3):
        if not isinstance(
            decoded,
            str,
        ):
            break

        stripped = decoded.strip()

        if not stripped:
            break

        try:
            decoded = json.loads(
                stripped
            )
        except (
            json.JSONDecodeError,
            TypeError,
        ):
            break

    return decoded


def _localized_order_text(
    value: Any,
) -> str | None:
    decoded = _decode_order_json(
        value
    )

    if isinstance(
        decoded,
        dict,
    ):
        for key in (
            "fr",
            "en",
            "ar",
        ):
            candidate = decoded.get(
                key
            )

            if (
                isinstance(
                    candidate,
                    str,
                )
                and candidate.strip()
            ):
                return (
                    candidate.strip()
                )

        return None

    if isinstance(
        decoded,
        str,
    ):
        cleaned = decoded.strip()

        return (
            cleaned
            or None
        )

    return None


def _normalize_order_items(
    value: Any,
) -> list[dict[str, Any]]:
    decoded = _decode_order_json(
        value
    )

    if not isinstance(
        decoded,
        list,
    ):
        return []

    items: list[
        dict[str, Any]
    ] = []

    for item in decoded:
        if not isinstance(
            item,
            dict,
        ):
            continue

        try:
            qty = int(
                item.get(
                    "qty",
                    0,
                )
                or 0
            )

            unit_price = int(
                item.get(
                    "unit_price_gnf",
                    0,
                )
                or 0
            )

        except (
            TypeError,
            ValueError,
        ):
            continue

        items.append(
            {
                "kind": (
                    item.get(
                        "kind"
                    )
                ),
                "ref": (
                    item.get(
                        "ref"
                    )
                ),
                "qty": qty,
                "unit_price_gnf": (
                    unit_price
                ),
                "label": (
                    str(
                        item.get(
                            "label"
                        )
                        or ""
                    ).strip()
                ),
            }
        )

    return items


def list_owner_orders(
    user_id: str,
) -> list[dict[str, Any]]:
    """
    Portail propriétaire — commandes.

    Source d'autorité :
        orders.customer_id = user_id

    Les lignes items legacy ne sont jamais reconstruites.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                o.id,
                o.order_ref,
                o.offer_code,
                o.amount_gnf,
                o.status,
                o.created_at,
                o.items,
                o.beacon_id,
                o.business_id,
                o.plan_id,
                o.formule_code,
                o.formule_label,
                p.code,
                p.name,
                p.active
            FROM public.orders o
            LEFT JOIN public.cms_plans p
                ON p.id = o.plan_id
            WHERE o.customer_id = %s
            ORDER BY o.created_at DESC
            LIMIT 100
            """,
            [
                user_id,
            ],
        )

        order_rows = (
            cursor.fetchall()
        )

    if not order_rows:
        return []

    order_ids = [
        str(row[0])
        for row in order_rows
    ]

    placeholders = ",".join(
        ["%s"] * len(order_ids)
    )


    # --------------------------------------------------------
    # Sites
    # --------------------------------------------------------

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT
                id,
                order_id,
                sequence_no,
                place_type,
                place_name,
                address_line,
                access_point_note,
                beacon_id,
                status
            FROM public.order_sites
            WHERE order_id IN (
                {placeholders}
            )
            ORDER BY
                order_id,
                sequence_no
            """,
            order_ids,
        )

        site_rows = (
            cursor.fetchall()
        )


    sites_by_order: dict[
        str,
        list[dict[str, Any]],
    ] = {}

    for row in site_rows:
        order_id = str(
            row[1]
        )

        sites_by_order.setdefault(
            order_id,
            [],
        ).append(
            {
                "id": str(
                    row[0]
                ),
                "sequence_no": int(
                    row[2]
                ),
                "place_type": row[3],
                "place_name": row[4],
                "address_line": row[5],
                "access_point_note": (
                    row[6]
                ),
                "beacon_id": (
                    str(row[7])
                    if row[7]
                    else None
                ),
                "status": row[8],
            }
        )


    # --------------------------------------------------------
    # Factures
    #
    # invoices.order_id n'est pas UNIQUE :
    # on retient la plus récente par issued_at.
    # --------------------------------------------------------

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT
                id,
                order_id,
                number,
                pdf_url,
                amount_gnf,
                status,
                issued_at,
                paid_at
            FROM public.invoices
            WHERE order_id IN (
                {placeholders}
            )
            ORDER BY
                order_id,
                issued_at DESC NULLS LAST
            """,
            order_ids,
        )

        invoice_rows = (
            cursor.fetchall()
        )


    invoice_by_order: dict[
        str,
        dict[str, Any],
    ] = {}

    for row in invoice_rows:
        order_id = str(
            row[1]
        )

        if order_id in invoice_by_order:
            continue

        invoice_by_order[
            order_id
        ] = {
            "id": str(
                row[0]
            ),
            "number": row[2],
            "pdf_url": row[3],
            "amount_gnf": int(
                row[4]
            ),
            "status": row[5],
            "issued_at": (
                row[6].isoformat()
                if row[6]
                else None
            ),
            "paid_at": (
                row[7].isoformat()
                if row[7]
                else None
            ),
        }


    # --------------------------------------------------------
    # Paiements
    #
    # La table actuelle ne possède pas created_at.
    # On ne prétend donc pas reconstruire une chronologie.
    # Les paiements confirmés/datés sont prioritaires.
    # --------------------------------------------------------

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT
                id,
                order_id,
                provider,
                external_ref,
                amount_gnf,
                status,
                paid_at,
                confirmed_at
            FROM public.payments
            WHERE order_id IN (
                {placeholders}
            )
            ORDER BY
                order_id,
                COALESCE(
                    confirmed_at,
                    paid_at
                ) DESC NULLS LAST
            """,
            order_ids,
        )

        payment_rows = (
            cursor.fetchall()
        )


    payment_by_order: dict[
        str,
        dict[str, Any],
    ] = {}

    for row in payment_rows:
        order_id = str(
            row[1]
        )

        if order_id in payment_by_order:
            continue

        payment_by_order[
            order_id
        ] = {
            "id": str(
                row[0]
            ),
            "provider": row[2],
            "external_ref": row[3],
            "amount_gnf": int(
                row[4]
            ),
            "status": row[5],
            "paid_at": (
                row[6].isoformat()
                if row[6]
                else None
            ),
            "confirmed_at": (
                row[7].isoformat()
                if row[7]
                else None
            ),
        }


    # --------------------------------------------------------
    # Payload client
    # --------------------------------------------------------

    result: list[
        dict[str, Any]
    ] = []

    for row in order_rows:
        (
            order_id_raw,
            order_ref,
            offer_code,
            amount_gnf,
            order_status,
            created_at,
            raw_items,
            beacon_id,
            business_id,
            plan_id,
            formule_code,
            formule_label,
            plan_code,
            plan_name,
            plan_active,
        ) = row

        order_id = str(
            order_id_raw
        )

        plan_label = (
            (
                formule_label.strip()
            )
            if (
                isinstance(
                    formule_label,
                    str,
                )
                and formule_label.strip()
            )
            else (
                _localized_order_text(
                    plan_name
                )
                or offer_code
            )
        )

        result.append(
            {
                "id": order_id,
                "order_ref": (
                    order_ref
                ),
                "offer_code": (
                    offer_code
                ),
                "amount_gnf": int(
                    amount_gnf
                ),
                "status": (
                    order_status
                ),
                "created_at": (
                    created_at.isoformat()
                    if created_at
                    else None
                ),
                "items": (
                    _normalize_order_items(
                        raw_items
                    )
                ),
                "beacon_id": (
                    str(beacon_id)
                    if beacon_id
                    else None
                ),
                "business_id": (
                    str(business_id)
                    if business_id
                    else None
                ),
                "plan": (
                    {
                        "id": (
                            str(plan_id)
                            if plan_id
                            else None
                        ),
                        "code": (
                            plan_code
                            or formule_code
                            or offer_code
                        ),
                        "label": (
                            plan_label
                        ),
                        "active": (
                            bool(
                                plan_active
                            )
                            if plan_active
                            is not None
                            else None
                        ),
                    }
                    if (
                        plan_id
                        or plan_code
                        or formule_code
                        or plan_label
                    )
                    else None
                ),
                "sites": (
                    sites_by_order.get(
                        order_id,
                        [],
                    )
                ),
                "payment": (
                    payment_by_order.get(
                        order_id
                    )
                ),
                "invoice": (
                    invoice_by_order.get(
                        order_id
                    )
                ),
            }
        )

    return result



def _split_owner_report_description(
    value: str | None,
) -> tuple[
    str | None,
    str | None,
]:
    """
    Compatibilité historique :

    [Admin] dans description séparait
    le texte client de la réponse équipe.
    """

    if value is None:
        return (
            None,
            None,
        )

    text = str(
        value
    ).strip()

    if not text:
        return (
            None,
            None,
        )

    marker = "[Admin]"

    index = text.find(
        marker
    )

    if index < 0:
        return (
            text,
            None,
        )

    description = (
        text[:index]
        .strip()
        or None
    )

    admin_response = (
        text[
            index
            + len(marker):
        ]
        .strip()
        or None
    )

    return (
        description,
        admin_response,
    )


def list_owner_reports(
    user_id: str,
) -> list[dict[str, Any]]:
    """
    Signalements appartenant exclusivement
    au compte authentifié.

    Les déménagements restent des reports
    avec reason='moving'.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                r.id,
                r.reason,
                r.description,
                r.status,
                r.created_at,
                b.public_number
            FROM public.reports r
            LEFT JOIN public.beacons b
                ON b.id = r.beacon_id
            WHERE r.reporter_id = %s
            ORDER BY r.created_at DESC
            LIMIT 100
            """,
            [
                user_id,
            ],
        )

        rows = cursor.fetchall()

    result: list[
        dict[str, Any]
    ] = []

    for row in rows:

        (
            description,
            admin_response,
        ) = (
            _split_owner_report_description(
                row[2]
            )
        )

        reason = row[1]

        result.append(
            {
                "id": str(
                    row[0]
                ),
                "type": (
                    "moving"
                    if reason == "moving"
                    else "report"
                ),
                "reason": reason,
                "description": (
                    description
                ),
                "status": row[3],
                "created_at": (
                    row[4].isoformat()
                    if row[4]
                    else None
                ),
                "public_number": (
                    row[5]
                    or None
                ),
                "admin_response": (
                    admin_response
                ),
            }
        )

    return result


def list_owner_claims(
    user_id: str,
) -> list[dict[str, Any]]:
    """
    Réclamations de propriété du compte.

    Important :
    evidence n'est volontairement jamais
    exposé dans ce payload de consultation.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                c.id,
                c.status,
                c.decision_note,
                c.created_at,
                c.decided_at,
                b.public_number
            FROM public.claim_requests c
            LEFT JOIN public.beacons b
                ON b.id = c.beacon_id
            WHERE c.requester_id = %s
            ORDER BY c.created_at DESC
            LIMIT 100
            """,
            [
                user_id,
            ],
        )

        rows = cursor.fetchall()

    return [
        {
            "id": str(
                row[0]
            ),
            "status": row[1],
            "decision_note": (
                row[2]
            ),
            "created_at": (
                row[3].isoformat()
                if row[3]
                else None
            ),
            "decided_at": (
                row[4].isoformat()
                if row[4]
                else None
            ),
            "public_number": (
                row[5]
                or None
            ),
        }
        for row in rows
    ]



class OwnerProfileNotFoundError(Exception):
    pass


def get_owner_profile(
    user_id: str,
) -> dict[str, Any]:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                full_name,
                phone,
                role,
                created_at
            FROM public.profiles
            WHERE id = %s
            """,
            [user_id],
        )

        row = cursor.fetchone()

    if not row:
        raise OwnerProfileNotFoundError(
            "Profil introuvable."
        )

    return {
        "id": str(row[0]),
        "full_name": (
            row[1]
            if row[1]
            else None
        ),
        "phone": (
            row[2]
            if row[2]
            else None
        ),
        "role": row[3],
        "created_at": (
            row[4].isoformat()
            if row[4]
            else None
        ),
    }


def update_owner_profile(
    user_id: str,
    changes: dict[str, Any],
) -> dict[str, Any]:
    """
    PATCH métier strictement partiel.

    Une clé absente n'est jamais interprétée
    comme une demande de mise à NULL.
    """

    assignments: list[str] = []
    params: list[Any] = []

    if "full_name" in changes:
        value = changes.get(
            "full_name"
        )

        clean_name = (
            value.strip()
            if isinstance(
                value,
                str,
            )
            else None
        )

        assignments.append(
            "full_name = %s"
        )

        params.append(
            clean_name
            or None
        )

    if "phone" in changes:
        value = changes.get(
            "phone"
        )

        clean_phone = (
            value.strip()
            if isinstance(
                value,
                str,
            )
            else None
        )

        assignments.append(
            "phone = %s"
        )

        params.append(
            clean_phone
            or None
        )

    if not assignments:
        raise ValueError(
            "Aucune modification fournie."
        )

    params.append(
        user_id
    )

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            UPDATE public.profiles
            SET {", ".join(assignments)}
            WHERE id = %s
            RETURNING
                id,
                full_name,
                phone,
                role,
                created_at
            """,
            params,
        )

        row = cursor.fetchone()

    if not row:
        raise OwnerProfileNotFoundError(
            "Profil introuvable."
        )

    return {
        "ok": True,
        "status": "updated",
        "message": "Profil mis à jour.",
        "profile": {
            "id": str(row[0]),
            "full_name": (
                row[1]
                if row[1]
                else None
            ),
            "phone": (
                row[2]
                if row[2]
                else None
            ),
            "role": row[3],
            "created_at": (
                row[4].isoformat()
                if row[4]
                else None
            ),
        },
    }


class OwnerAccountDeactivationForbiddenError(Exception):
    pass


class OwnerAccountSubscriptionActiveError(Exception):
    pass


class OwnerAccountAlreadyDeactivatedError(Exception):
    pass


class OwnerSessionRevocationError(Exception):
    pass


@transaction.atomic
def deactivate_owner_account(
    *,
    user_id: str,
) -> dict[str, Any]:
    """
    Désactive le compte Adresse GN sans supprimer les données métier.
    Le self-service est strictement réservé au rôle user.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                id,
                role,
                account_status,
                deactivated_at
            FROM public.profiles
            WHERE id = %s
            FOR UPDATE
            """,
            [user_id],
        )
        profile = cursor.fetchone()

    if profile is None:
        raise OwnerProfileNotFoundError(
            "Profil introuvable."
        )

    profile_id, role, account_status, _ = profile

    if role != "user":
        raise OwnerAccountDeactivationForbiddenError(
            "La désactivation en libre-service est réservée "
            "aux comptes utilisateur."
        )

    if account_status != "active":
        raise OwnerAccountAlreadyDeactivatedError(
            "Ce compte est déjà désactivé."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM public.subscriptions
                WHERE
                    customer_id = %s
                    AND status = 'active'
                    AND auto_renew IS TRUE
            )
            """,
            [user_id],
        )
        active_auto_renew = bool(
            cursor.fetchone()[0]
        )

    if active_auto_renew:
        raise OwnerAccountSubscriptionActiveError(
            "Un abonnement avec renouvellement automatique est encore actif. "
            "Annulez-le avant de désactiver le compte."
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.profiles
            SET
                account_status = 'deactivated',
                deactivated_at = NOW()
            WHERE
                id = %s
                AND account_status = 'active'
            RETURNING deactivated_at
            """,
            [user_id],
        )
        updated = cursor.fetchone()

    if updated is None:
        raise OwnerAccountAlreadyDeactivatedError(
            "Ce compte est déjà désactivé."
        )

    deactivated_at = updated[0]

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM public.push_subscriptions
            WHERE user_id = %s
            """,
            [user_id],
        )
        revoked_push_count = int(
            cursor.rowcount
        )

    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO public.audit_logs
                (
                    actor_id,
                    action,
                    entity,
                    entity_id,
                    before,
                    after
                )
            VALUES
                (
                    %s,
                    'account_deactivated',
                    'profile',
                    %s,
                    jsonb_build_object(
                        'account_status',
                        'active',
                        'deactivated_at',
                        NULL
                    ),
                    jsonb_build_object(
                        'account_status',
                        'deactivated',
                        'deactivated_at',
                        %s
                    )
                )
            RETURNING id
            """,
            [
                user_id,
                profile_id,
                deactivated_at,
            ],
        )
        audit_id = cursor.fetchone()[0]

    return {
        "ok": True,
        "status": "deactivated",
        "deactivated_at": deactivated_at.isoformat(),
        "audit_id": str(audit_id),
        "push_subscriptions_revoked": revoked_push_count,
    }


def revoke_owner_supabase_sessions(
    *,
    access_token: str,
) -> None:
    """
    Révoque globalement les sessions Supabase du JWT utilisateur fourni.
    Django + RLS restent la protection immédiate des JWT déjà émis.
    """

    from urllib.error import (
        HTTPError,
        URLError,
    )
    from urllib.request import (
        Request,
        urlopen,
    )

    from django.conf import settings

    token = str(
        access_token
        or ""
    ).strip()

    if not token:
        raise OwnerSessionRevocationError(
            "Jeton Supabase absent."
        )

    request = Request(
        (
            f"{settings.SUPABASE_URL}"
            "/auth/v1/logout?scope=global"
        ),
        data=b"",
        headers={
            "Accept": "application/json",
            "apikey": settings.SUPABASE_PUBLISHABLE_KEY,
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )

    try:
        with urlopen(
            request,
            timeout=8,
        ) as response:
            response.read()

    except (
        HTTPError,
        URLError,
        TimeoutError,
    ) as exc:
        raise OwnerSessionRevocationError(
            "Impossible de révoquer les sessions Supabase."
        ) from exc

def _owner_establishment_rights(capabilities) -> dict[str, bool]:
    return {
        "can_edit_profile": has_capability(capabilities, BUSINESS_PROFILE),
        "can_edit_media": has_capability(capabilities, BUSINESS_MEDIA_HOURS),
    }


def get_owner_establishment(
    *,
    user_id: str,
    address_id: str,
) -> dict[str, Any]:
    """Fiche du lieu d'une adresse possedee + droits de modification de son forfait."""
    resolved = get_owner_address_capabilities(user_id=user_id, address_id=address_id, allow_team=True)
    with connection.cursor() as cursor:
        establishment = fetch_establishment(cursor, address_id)
    return {
        "establishment": establishment,
        **_owner_establishment_rights(resolved["effective_capabilities"]),
    }


@transaction.atomic
def update_owner_establishment(
    *,
    user_id: str,
    address_id: str,
    fields: dict[str, Any],
) -> dict[str, Any]:
    """Modifie la fiche du lieu. Nom, telephone, horaires : droit business_profile.
    Description et image : droit business_media_hours."""
    resolved = get_owner_address_capabilities(user_id=user_id, address_id=address_id, allow_team=True)
    rights = _owner_establishment_rights(resolved["effective_capabilities"])

    if set(fields) & PROFILE_FIELDS and not rights["can_edit_profile"]:
        raise OwnerCapabilityDeniedError(
            "Modifier le nom, le téléphone et les horaires nécessite un forfait professionnel."
        )
    if set(fields) & MEDIA_FIELDS and not rights["can_edit_media"]:
        raise OwnerCapabilityDeniedError(
            "Modifier la description et l'image nécessite le forfait Pro Plus."
        )

    with connection.cursor() as cursor:
        kind = fetch_address_kind(cursor, address_id, for_update=True)
        if kind is None:
            raise OwnerAddressAccessError("Cette adresse ne vous appartient pas.")
        if kind["category"] == "habitation":
            raise OwnerAddressStateError("Une habitation n'a pas de fiche de lieu.")
        if fetch_establishment(cursor, address_id) is None and "business_name" not in fields:
            raise EstablishmentValidationError(
                "business_name", "Le nom du lieu est obligatoire pour créer la fiche."
            )
        before, after = save_establishment(cursor, address_id, fields)
        insert_audit(
            cursor,
            actor_id=user_id,
            action="establishment.owner_save",
            entity_id=address_id,
            before=before,
            after=after,
        )

    return {"establishment": after, **rights}
