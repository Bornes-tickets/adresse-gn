from django.urls import path

from .partner_views import PartnerAddressesView, PartnerReviewsView, PartnerStatisticsView

urlpatterns = [
    path("addresses/", PartnerAddressesView.as_view(), name="partner-addresses"),
    path("addresses/<str:number>/reviews/", PartnerReviewsView.as_view(), name="partner-reviews"),
    path("statistics/", PartnerStatisticsView.as_view(), name="partner-statistics"),
]
