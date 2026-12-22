from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.models import RoleName
from apps.users.permissions import IsAdminOrCommittee

from .serializers import AdminDashboardAnalyticsSerializer, AuthorMetricsSerializer
from .services import AdminDashboardAnalyticsService, AuthorMetricsService


class AdminDashboardAnalyticsView(APIView):
    permission_classes = [IsAdminOrCommittee]

    def get(self, request):
        metrics = AdminDashboardAnalyticsService.get_metrics()
        serializer = AdminDashboardAnalyticsSerializer(metrics)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AuthorDashboardMetricsView(APIView):
    """
    HU-20 (GCDC-193): Métricas privadas del autor autenticado vía JWT.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not request.user.has_role(RoleName.AUTOR):
            return Response(
                {"detail": "Solo los autores pueden consultar este dashboard."},
                status=status.HTTP_403_FORBIDDEN,
            )
        metrics = AuthorMetricsService.get_metrics_for_user(request.user)
        serializer = AuthorMetricsSerializer(metrics)
        return Response(serializer.data, status=status.HTTP_200_OK)
