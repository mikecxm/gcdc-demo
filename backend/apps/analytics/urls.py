from django.urls import path

from .views import AuthorDashboardMetricsView

urlpatterns = [
    path(
        "author-dashboard/",
        AuthorDashboardMetricsView.as_view(),
        name="author-dashboard-metrics",
    ),
    path(
        "author-metrics/",
        AuthorDashboardMetricsView.as_view(),
        name="author-metrics",
    ),
]
