from rest_framework import serializers, status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.permissions import IsAdminOnly

from .models import Conference, ThematicLine
from .serializers import ConferenceConfigurationSerializer


class ThematicLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = ThematicLine
        fields = ["id", "name"]


class ThematicLineListView(ListAPIView):
    """GET /api/v1/conferences/thematic-lines/ : las 5 líneas temáticas oficiales."""

    queryset = ThematicLine.objects.all()
    serializer_class = ThematicLineSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None  # Son solo 5: se devuelve la lista completa


class ConferenceConfigurationView(APIView):
    permission_classes = [IsAuthenticated, IsAdminOnly]

    @staticmethod
    def get_current_conference():
        return Conference.objects.order_by("-event_start_date", "-id").first()

    def get(self, request):
        conference = self.get_current_conference()
        if conference is None:
            return Response(
                {"configuration": None},
                status=status.HTTP_200_OK,
            )
        serializer = ConferenceConfigurationSerializer(conference)
        return Response(
            {"configuration": serializer.data},
            status=status.HTTP_200_OK,
        )

    def put(self, request):
        conference = self.get_current_conference()
        serializer = ConferenceConfigurationSerializer(
            conference,
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        response_status = (
            status.HTTP_200_OK if conference else status.HTTP_201_CREATED
        )
        return Response(
            {"configuration": serializer.data},
            status=response_status,
        )