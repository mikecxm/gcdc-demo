from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AgendaSesion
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

        updated_session = reassign_session(
            session_id, serializer.validated_data, request.user
        )
        return Response(updated_session, status=status.HTTP_200_OK)


class PublishScheduleView(APIView):
    """
    HU-17 (GCDC-181): Publica oficialmente la agenda vigente del evento.
    """

    permission_classes = [IsAuthenticated, IsCommitteeOrAdmin]

    def post(self, request):
        result = publish_schedule(request.user)
        return Response(result, status=status.HTTP_200_OK)


class PublicScheduleView(APIView):
    """Expone solo las sesiones publicadas y admite filtros por día o sala."""

    permission_classes = [AllowAny]

    def get(self, request):
        day_filter = request.query_params.get("day") or None
        room_param = request.query_params.get("room_id")
        room_filter = None
        if room_param:
            try:
                room_filter = int(room_param)
            except ValueError:
                return Response(
                    {"detail": "El parámetro room_id debe ser un entero válido."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        published_sessions = list(
            AgendaSesion.objects.filter(agenda_publicada=True)
            .select_related(
                "articulo",
                "articulo__thematic_line",
                "articulo__responsible_author",
                "sala",
                "sala__id_conferencia",
            )
            .prefetch_related("articulo__coauthors", "articulo__versions")
            .order_by("dia_semana", "hora_inicio", "sala__nombre_sala")
        )
        if not published_sessions:
            return Response(
                {
                    "publication": {
                        "status": "unpublished",
                        "published_at": None,
                        "version": None,
                    },
                    "filters": {"day": day_filter, "room_id": room_filter},
                    "available_days": [],
                    "available_rooms": [],
                    "total_sessions": 0,
                    "sessions": [],
                },
                status=status.HTTP_200_OK,
            )

        available_days = sorted(
            {session.dia_semana.isoformat() for session in published_sessions}
        )
        rooms_by_id = {
            session.sala_id: {
                "id": session.sala_id,
                "name": session.sala.nombre_sala,
            }
            for session in published_sessions
        }
        available_rooms = sorted(rooms_by_id.values(), key=lambda room: room["name"])
        filtered_sessions = [
            session
            for session in published_sessions
            if (day_filter is None or session.dia_semana.isoformat() == day_filter)
            and (room_filter is None or session.sala_id == room_filter)
        ]
        sessions_data = []
        for session in filtered_sessions:
            article = session.articulo
            versions = list(article.versions.all())
            latest_version = (
                max(versions, key=lambda version: version.version_number)
                if versions
                else None
            )
            pdf_url = latest_version.pdf_url if latest_version else None
            pdf_available = bool(pdf_url and str(pdf_url).strip())
            sessions_data.append(
                {
                    "session_id": session.pk,
                    "date": session.dia_semana.isoformat(),
                    "start_time": session.hora_inicio.strftime("%H:%M:%S"),
                    "end_time": session.hora_fin.strftime("%H:%M:%S"),
                    "room": {
                        "id": session.sala_id,
                        "name": session.sala.nombre_sala,
                    },
                    "paper": {
                        "title": article.title,
                        "thematic_line": article.thematic_line.name,
                        "abstract": article.abstract,
                        "keywords": [
                            keyword.strip()
                            for keyword in (article.keywords or "").split(",")
                            if keyword.strip()
                        ],
                        "authors": [
                            {
                                "name": article.responsible_author.full_name,
                                "affiliation": article.responsible_author.affiliation or "",
                                "role": "responsible",
                            },
                            *[
                                {
                                    "name": coauthor.full_name,
                                    "affiliation": coauthor.affiliation or "",
                                    "role": "coauthor",
                                }
                                for coauthor in article.coauthors.all()
                            ],
                        ],
                        "pdf": {
                            "available": pdf_available,
                            "download_url": str(pdf_url) if pdf_available else None,
                        },
                    },
                }
            )

        return Response(
            {
                "publication": {
                    "status": "published",
                    "published_at": None,
                    "version": filtered_sessions[0].sala.id_conferencia_id
                    if filtered_sessions
                    else published_sessions[0].sala.id_conferencia_id,
                },
                "filters": {"day": day_filter, "room_id": room_filter},
                "available_days": available_days,
                "available_rooms": available_rooms,
                "total_sessions": len(sessions_data),
                "sessions": sessions_data,
            },
            status=status.HTTP_200_OK,
        )
