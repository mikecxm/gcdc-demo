from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import AuthorMetricsSerializer
from .services import AuthorMetricsService


class AuthorDashboardMetricsView(APIView):
    """
    HU-20 (GCDC-193): Métricas privadas del autor autenticado vía JWT.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        metrics = AuthorMetricsService.get_metrics_for_user(request.user)
        serializer = AuthorMetricsSerializer(metrics)
        return Response(serializer.data, status=status.HTTP_200_OK)
