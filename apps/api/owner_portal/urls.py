from django.urls import path

from .fiche_views import (
    OwnerFicheView,
    OwnerOfferDetailView,
    OwnerOffersView,
    OwnerPhotoDetailView,
    OwnerPhotosView,
    OwnerReviewReplyView,
    OwnerStatisticsView,
)
from .team_views import OwnerApiKeyDetailView, OwnerApiKeysView, OwnerTeamMemberView, OwnerTeamView
from .views import (
    OwnerBeaconDetailView,
    OwnerBeaconListView,
    OwnerDashboardView,
    OwnerEstablishmentView,
    OwnerBeaconSuspendView,
    OwnerFavoriteDetailView,
    OwnerFavoriteListCreateView,
    OwnerMovingReportView,
    OwnerOrderListView,
    OwnerReportListView,
    OwnerClaimListView,
    OwnerProfileView,
    OwnerAccountDeactivateView,
)


urlpatterns = [
    path(
        "account/deactivate/",
        OwnerAccountDeactivateView.as_view(),
        name="owner-account-deactivate",
    ),

    path(
        "profile/",
        OwnerProfileView.as_view(),
        name="owner-profile",
    ),

    path(
        "reports/",
        OwnerReportListView.as_view(),
        name="owner-reports",
    ),

    path(
        "claims/",
        OwnerClaimListView.as_view(),
        name="owner-claims",
    ),

    path(
        "orders/",
        OwnerOrderListView.as_view(),
        name="owner-orders",
    ),

    path(
        "favorites/",
        OwnerFavoriteListCreateView.as_view(),
        name="owner-favorites",
    ),

    path(
        "favorites/<uuid:favorite_id>/",
        OwnerFavoriteDetailView.as_view(),
        name="owner-favorite-detail",
    ),

    path("api-keys/", OwnerApiKeysView.as_view(), name="owner-api-keys"),
    path("api-keys/<uuid:key_id>/", OwnerApiKeyDetailView.as_view(), name="owner-api-key"),
    path("team/", OwnerTeamView.as_view(), name="owner-team"),
    path("team/<uuid:member_id>/", OwnerTeamMemberView.as_view(), name="owner-team-member"),
    path("statistics/", OwnerStatisticsView.as_view(), name="owner-statistics"),

    path(
        "dashboard/",
        OwnerDashboardView.as_view(),
        name="owner-dashboard",
    ),

    # Canonical Owner API: address is the domain resource.
    # Legacy /beacons routes remain below as compatibility aliases.
    path(
        "addresses/",
        OwnerBeaconListView.as_view(),
        name="owner-addresses",
    ),

    path(
        "addresses/<uuid:address_id>/",
        OwnerBeaconDetailView.as_view(),
        name="owner-address-detail",
    ),

    path(
        "addresses/<uuid:address_id>/suspend/",
        OwnerBeaconSuspendView.as_view(),
        name="owner-address-suspend",
    ),

    path(
        "addresses/<uuid:address_id>/moving-report/",
        OwnerMovingReportView.as_view(),
        name="owner-address-moving-report",
    ),

    path(
        "beacons/",
        OwnerBeaconListView.as_view(),
        name="owner-beacons",
    ),

    path(
        "beacons/<uuid:address_id>/",
        OwnerBeaconDetailView.as_view(),
        name="owner-beacon-detail",
    ),

    path(
        "beacons/<uuid:address_id>/suspend/",
        OwnerBeaconSuspendView.as_view(),
        name="owner-beacon-suspend",
    ),

    path(
        "addresses/<uuid:address_id>/establishment/",
        OwnerEstablishmentView.as_view(),
        name="owner-address-establishment",
    ),

    path("addresses/<uuid:address_id>/fiche/", OwnerFicheView.as_view(), name="owner-fiche"),
    path("addresses/<uuid:address_id>/fiche/offers/", OwnerOffersView.as_view(), name="owner-fiche-offers"),
    path("addresses/<uuid:address_id>/fiche/offers/<uuid:offer_id>/", OwnerOfferDetailView.as_view(), name="owner-fiche-offer"),
    path("addresses/<uuid:address_id>/fiche/reviews/<uuid:review_id>/reply/", OwnerReviewReplyView.as_view(), name="owner-fiche-review-reply"),
    path("addresses/<uuid:address_id>/fiche/photos/", OwnerPhotosView.as_view(), name="owner-fiche-photos"),
    path("addresses/<uuid:address_id>/fiche/photos/<uuid:photo_id>/", OwnerPhotoDetailView.as_view(), name="owner-fiche-photo"),

    path(
        "beacons/<uuid:address_id>/moving-report/",
        OwnerMovingReportView.as_view(),
        name="owner-beacon-moving-report",
    ),
]
