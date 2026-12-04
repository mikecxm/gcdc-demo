from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsScientificCommittee
from .serializers import ScheduleGenerateInputSerializer
from .services import ScheduleOptimizationEngine


class GenerateScheduleView(APIView):
    """
    HU-16 (GCDC-21): Genera la matriz óptima de horarios para artículos
    con aval para presentación y la persiste en base de datos.
    """

    permission_classes = [IsAuthenticated, IsScientificCommittee]

    def post(self, request):
        serializer = ScheduleGenerateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = ScheduleOptimizationEngine.generate(serializer.validated_data)
        return Response(result, status=status.HTTP_201_CREATED)
