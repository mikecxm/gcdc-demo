from django.urls import path

from .views import GenerateScheduleView

urlpatterns = [
    path("generate/", GenerateScheduleView.as_view(), name="schedule-generate"),
]
