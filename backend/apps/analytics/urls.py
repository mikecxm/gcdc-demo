from django.urls import path

from .views import AdminDashboardAnalyticsView, AuthorDashboardMetricsView

urlpatterns = [
    path(
        "admin-dashboard/",
        AdminDashboardAnalyticsView.as_view(),
        name="admin-dashboard",
    ),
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
