from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsCommitteeOrAdmin, IsScientificCommittee
from .serializers import ScheduleGenerateInputSerializer, SessionReassignInputSerializer
from .services import ScheduleOptimizationEngine, publish_schedule, reassign_session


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


class ReassignSessionView(APIView):
    """
    HU-17 (GCDC-181): Reubica manualmente una sesión validando colisiones.
    """

    permission_classes = [IsAuthenticated, IsCommitteeOrAdmin]

    def patch(self, request, session_id):
        serializer = SessionReassignInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated_session = reassign_session(session_id, serializer.validated_data)
        return Response(updated_session, status=status.HTTP_200_OK)


class PublishScheduleView(APIView):
    """
    HU-17 (GCDC-181): Publica oficialmente la agenda vigente del evento.
    """

    permission_classes = [IsAuthenticated, IsCommitteeOrAdmin]

    def post(self, request):
        result = publish_schedule()
        return Response(result, status=status.HTTP_200_OK)
