from django.urls import path

from .views import (
    AgentBadgeLoginView,
    AgentHistoryListView,
    AgentMeView,
    AgentTaskListView,
)


from .views import AgentTaskCompleteView, AgentPositionCheckView
from .fiche_views import (
    AgentFicheView,
    AgentOfferDetailView,
    AgentOffersView,
    AgentPhotoDetailView,
    AgentPhotosView,
)


urlpatterns = [
    path(
        "login/",
        AgentBadgeLoginView.as_view(),
        name="agent-login",
    ),
    path(
        "me/",
        AgentMeView.as_view(),
        name="agent-me",
    ),
    path(
        "tasks/",
        AgentTaskListView.as_view(),
        name="agent-tasks",
    ),

    path(
        "history/",
        AgentHistoryListView.as_view(),
        name="agent-history",
    ),


    path(
        (
            "tasks/"
            "<uuid:pending_installation_id>/"
            "complete/"
        ),
        AgentTaskCompleteView.as_view(),
        name="agent-task-complete",
    ),

    path("tasks/<uuid:pending_installation_id>/position-check/", AgentPositionCheckView.as_view(), name="agent-position-check"),
    path("tasks/<uuid:pending_installation_id>/fiche/", AgentFicheView.as_view(), name="agent-fiche"),
    path("tasks/<uuid:pending_installation_id>/fiche/offers/", AgentOffersView.as_view(), name="agent-fiche-offers"),
    path("tasks/<uuid:pending_installation_id>/fiche/offers/<uuid:offer_id>/", AgentOfferDetailView.as_view(), name="agent-fiche-offer"),
    path("tasks/<uuid:pending_installation_id>/fiche/photos/", AgentPhotosView.as_view(), name="agent-fiche-photos"),
    path("tasks/<uuid:pending_installation_id>/fiche/photos/<uuid:photo_id>/", AgentPhotoDetailView.as_view(), name="agent-fiche-photo"),
]
