from .global_action_views import (
    BackofficeActionCatalogView,
    BackofficeActionExecuteView,
)

from .global_resource_views import (
    BackofficeResourceListView,
)
from .global_views import (
    BackofficeNavigationView,
    BackofficeRoleDashboardView,
)
from .address_views import (
    AddressDetailView,
    AddressEstablishmentView,
    AddressListView,
)
from .fiche_views import (
    AddressFicheView,
    AddressOfferDetailView,
    AddressOffersView,
    AddressPhotoDetailView,
    AddressPhotosView,
    ReviewModerationView,
)
from .beacon_views import (
    BeaconDetailView,
    BeaconListView,
)
from django.urls import path

from .views import (
    AdminDashboardView,
    AccountListView,
    AccountReactivateView,
    BackofficeMeView,
    ClaimDecisionView,
    ClaimListView,
    InstallationUninstallView,
    PhysicalInstallationAssignView,
    PhysicalInstallationFieldCompleteView,
    PhysicalAddressPublishView,
    PhysicalInstallationReassignView,
    PhysicalInstallationScheduleView,
    PhysicalInstallationValidateView,
)


urlpatterns = [
    path(
        "actions/<str:resource>/<str:action>/",
        BackofficeActionExecuteView.as_view(),
        name="backoffice-action-execute",
    ),
    path(
        "actions/<str:resource>/",
        BackofficeActionCatalogView.as_view(),
        name="backoffice-action-catalog",
    ),

    path(
        "resources/<str:resource>/",
        BackofficeResourceListView.as_view(),
        name="backoffice-resource-list",
    ),
    path(
        "navigation/",
        BackofficeNavigationView.as_view(),
        name="backoffice-navigation",
    ),
    path(
        "role-dashboard/",
        BackofficeRoleDashboardView.as_view(),
        name="backoffice-role-dashboard",
    ),
    path(
        "addresses/",
        AddressListView.as_view(),
        name="backoffice-addresses",
    ),
    path(
        "addresses/<uuid:address_id>/",
        AddressDetailView.as_view(),
        name="backoffice-address-detail",
    ),
    path(
        "addresses/<uuid:address_id>/establishment/",
        AddressEstablishmentView.as_view(),
        name="backoffice-address-establishment",
    ),
    path("addresses/<uuid:address_id>/fiche/", AddressFicheView.as_view(), name="backoffice-address-fiche"),
    path("addresses/<uuid:address_id>/offers/", AddressOffersView.as_view(), name="backoffice-address-offers"),
    path("addresses/<uuid:address_id>/offers/<uuid:offer_id>/", AddressOfferDetailView.as_view(),
         name="backoffice-address-offer"),
    path("addresses/<uuid:address_id>/photos/", AddressPhotosView.as_view(), name="backoffice-address-photos"),
    path("addresses/<uuid:address_id>/photos/<uuid:photo_id>/", AddressPhotoDetailView.as_view(),
         name="backoffice-address-photo"),
    path("reviews/<uuid:review_id>/", ReviewModerationView.as_view(), name="backoffice-review"),
    path(
        "beacons/",
        BeaconListView.as_view(),
        name="backoffice-beacons",
    ),
    path(
        "beacons/<uuid:beacon_id>/",
        BeaconDetailView.as_view(),
        name="backoffice-beacon-detail",
    ),
    path(
        "dashboard/",
        AdminDashboardView.as_view(),
        name="backoffice-dashboard",
    ),
    path(
        "me/",
        BackofficeMeView.as_view(),
        name="backoffice-me",
    ),

    path(
        "claims/",
        ClaimListView.as_view(),
        name="backoffice-claims",
    ),

    path(
        "claims/<uuid:claim_id>/decision/",
        ClaimDecisionView.as_view(),
        name="backoffice-claim-decision",
    ),
]


urlpatterns += [
    path(
        "accounts/<uuid:user_id>/reactivate/",
        AccountReactivateView.as_view(),
        name="backoffice-account-reactivate",
    ),
]

urlpatterns += [
    path(
        "accounts/",
        AccountListView.as_view(),
        name="backoffice-accounts",
    ),
]



urlpatterns += [
    path(
        "pending-installations/"
        "<uuid:pending_installation_id>/"
        "assign/",
        PhysicalInstallationAssignView.as_view(),
        name="backoffice-physical-installation-assign",
    ),
    path(
        "pending-installations/"
        "<uuid:pending_installation_id>/"
        "reassign/",
        PhysicalInstallationReassignView.as_view(),
        name="backoffice-physical-installation-reassign",
    ),
    path(
        "pending-installations/"
        "<uuid:pending_installation_id>/"
        "schedule/",
        PhysicalInstallationScheduleView.as_view(),
        name="backoffice-physical-installation-schedule",
    ),
    path(
        "pending-installations/"
        "<uuid:pending_installation_id>/"
        "publish/",
        PhysicalAddressPublishView.as_view(),
        name="backoffice-physical-address-publish",
    ),
    path(
        "pending-installations/"
        "<uuid:pending_installation_id>/"
        "validate/",
        PhysicalInstallationValidateView.as_view(),
        name="backoffice-physical-installation-validate",
    ),
    path(
        "pending-installations/"
        "<uuid:pending_installation_id>/"
        "field-complete/",
        PhysicalInstallationFieldCompleteView.as_view(),
        name=(
            "backoffice-physical-installation-field-complete"
        ),
    ),
    path(
        "installations/"
        "<uuid:installation_id>/"
        "uninstall/",
        InstallationUninstallView.as_view(),
        name=(
            "backoffice-installation-uninstall"
        ),
    ),
]
