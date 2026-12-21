from django.urls import path

from .views import (
    GenerateScheduleView,
    PublicScheduleView,
    PublishScheduleView,
    ReassignSessionView,
)

urlpatterns = [
    path("generate/", GenerateScheduleView.as_view(), name="schedule-generate"),
    path(
        "sessions/<int:session_id>/reassign/",
        ReassignSessionView.as_view(),
        name="schedule-session-reassign",
    ),
    path("publish/", PublishScheduleView.as_view(), name="schedule-publish"),
    path("public/", PublicScheduleView.as_view(), name="schedule-public"),
]
