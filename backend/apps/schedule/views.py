from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AgendaSesion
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


class PublicScheduleView(APIView):
    """
    HU-18 (GCDC-185): Endpoint público de consulta de agenda con caché de 5 minutos,
    filtros opcionales (?day=YYYY-MM-DD, ?room_id=X) y optimización ORM sin N+1.
    """

    permission_classes = [AllowAny]

    @method_decorator(cache_page(60 * 5))
    def get(self, request):
        day_param = request.query_params.get("day") or None
        room_param = request.query_params.get("room_id")
        room_id_filter = None
        if room_param is not None and room_param != "":
            try:
                room_id_filter = int(room_param)
            except ValueError:
                return Response(
                    {"detail": "El parámetro room_id debe ser un entero válido."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        published_qs = (
            AgendaSesion.objects.filter(agenda_publicada=True)
            .select_related(
                "articulo",
                "sala",
                "articulo__thematic_line",
                "articulo__responsible_author",
            )
            .prefetch_related("articulo__coauthors", "articulo__versions")
            .order_by("dia_semana", "hora_inicio", "sala__nombre_sala")
        )

        all_published = list(published_qs)
        if not all_published:
            return Response(
                {
                    "publication": {
                        "status": "unpublished",
                        "published_at": None,
                        "version": None,
                    },
                    "filters": {
                        "day": day_param,
                        "room_id": room_id_filter,
                    },
                    "available_days": [],
                    "available_rooms": [],
                    "total_sessions": 0,
                    "sessions": [],
                },
                status=status.HTTP_200_OK,
            )

        available_days = sorted({str(s.dia_semana) for s in all_published})
        rooms_map = {}
        for s in all_published:
            if s.sala_id not in rooms_map:
                rooms_map[s.sala_id] = {
                    "id": s.sala.id_sala,
                    "name": s.sala.nombre_sala,
                }
        available_rooms = sorted(rooms_map.values(), key=lambda r: r["name"])
        config_version = all_published[0].sala.id_conferencia_id

        filtered = all_published
        if day_param:
            filtered = [s for s in filtered if str(s.dia_semana) == day_param]
        if room_id_filter is not None:
            filtered = [s for s in filtered if s.sala_id == room_id_filter]

        sessions_payload = []
        for s in filtered:
            article = s.articulo
            keywords = [
                kw.strip()
                for kw in (article.keywords or "").split(",")
                if kw.strip()
            ]
            authors = [
                {
                    "name": article.responsible_author.full_name,
                    "affiliation": article.responsible_author.affiliation or "",
                    "role": "responsible",
                }
            ]
            for coauthor in article.coauthors.all():
                authors.append(
                    {
                        "name": coauthor.full_name,
                        "affiliation": coauthor.affiliation or "",
                        "role": "coauthor",
                    }
                )

            versions = list(article.versions.all())
            latest_version = (
                max(versions, key=lambda v: v.version_number) if versions else None
            )
            pdf_url = latest_version.pdf_url if latest_version else None
            pdf_available = bool(pdf_url and str(pdf_url).strip())

            sessions_payload.append(
                {
                    "session_id": s.id,
                    "date": str(s.dia_semana),
                    "start_time": s.hora_inicio.strftime("%H:%M:%S"),
                    "end_time": s.hora_fin.strftime("%H:%M:%S"),
                    "room": {
                        "id": s.sala.id_sala,
                        "name": s.sala.nombre_sala,
                    },
                    "paper": {
                        "title": article.title,
                        "thematic_line": article.thematic_line.name,
                        "abstract": article.abstract,
                        "keywords": keywords,
                        "authors": authors,
                        "pdf": {
                            "available": pdf_available,
                            "download_url": pdf_url if pdf_available else None,
                        },
                    },
                }
            )

        return Response(
            {
                "publication": {
                    "status": "published",
                    "published_at": None,
                    "version": config_version,
                },
                "filters": {
                    "day": day_param,
                    "room_id": room_id_filter,
                },
                "available_days": available_days,
                "available_rooms": available_rooms,
                "total_sessions": len(sessions_payload),
                "sessions": sessions_payload,
            },
            status=status.HTTP_200_OK,
        )
