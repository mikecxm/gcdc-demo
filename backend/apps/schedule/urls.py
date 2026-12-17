from django.urls import path

from .views import GenerateScheduleView, PublicScheduleView

urlpatterns = [
    path("generate/", GenerateScheduleView.as_view(), name="schedule-generate"),
    path("public/", PublicScheduleView.as_view(), name="schedule-public"),
]
