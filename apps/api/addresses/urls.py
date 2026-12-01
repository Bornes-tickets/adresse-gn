from django.urls import path

from .views import (
    AddressClaimView,
    AddressDetailView,
    AddressFicheView,
    AddressReviewView,
    ReviewReportView,
    AddressFavoriteView,
    AddressReportView,
    AddressSearchView,
    PlaceSearchView,
    RouteLogView,
)


urlpatterns = [
    path("reviews/<uuid:review_id>/report/", ReviewReportView.as_view(), name="review-report"),
    path("<str:number>/fiche/", AddressFicheView.as_view(), name="address-fiche"),
    path("<str:number>/review/", AddressReviewView.as_view(), name="address-review"),
    path(
        "places/",
        PlaceSearchView.as_view(),
        name="place-search",
    ),

    path(
        "search/",
        AddressSearchView.as_view(),
        name="address-search",
    ),

    path(
        "<str:number>/route/",
        RouteLogView.as_view(),
        name="address-route-log",
    ),

    path(
        "<str:number>/report/",
        AddressReportView.as_view(),
        name="address-report",
    ),

    path(
        "<str:number>/favorite/",
        AddressFavoriteView.as_view(),
        name="address-favorite",
    ),

    path(
        "<str:number>/claim/",
        AddressClaimView.as_view(),
        name="address-claim",
    ),

    path(
        "<str:number>/",
        AddressDetailView.as_view(),
        name="address-detail",
    ),
]