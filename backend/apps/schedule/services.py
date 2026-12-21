import time as perf_time
from collections import defaultdict
from datetime import datetime, timedelta

from django.core.cache import cache
from django.db import transaction
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.conferences.models import Article, ArticleStatus, ThematicLine

from .models import AgendaSesion, ConferenciaConfig, Sala, ScheduleAuditEvent
from .serializers import AgendaSesionOutputSerializer


class PublishedScheduleConflict(APIException):
    status_code = 409
    default_detail = (
        "No se puede regenerar la configuración porque contiene sesiones publicadas."
    )
    default_code = "published_schedule_conflict"


class ScheduleOptimizationEngine:
    """
    HU-16 (GCDC-21): Motor de generación inteligente de agenda con heurística voraz
    por afinidad temática y satisfacción de restricciones (cero colisiones de sala
    y cero colisiones de autor/coautor).
    """

    @staticmethod
    def _build_daily_slots(work_start, work_end, lunch_start, lunch_end, duration_minutes):
        """Genera bloques consecutivos excluyendo cualquier solapamiento con el almuerzo."""
        base_date = datetime(2000, 1, 1)
        cursor = datetime.combine(base_date, work_start)
        end_dt = datetime.combine(base_date, work_end)
        lunch_start_dt = datetime.combine(base_date, lunch_start)
        lunch_end_dt = datetime.combine(base_date, lunch_end)
        step = timedelta(minutes=duration_minutes)

        slots = []
        while cursor + step <= end_dt:
            slot_end = cursor + step
            # Solapamiento estricto con [hora_inicio_almuerzo, hora_fin_almuerzo)
            overlaps_lunch = cursor < lunch_end_dt and slot_end > lunch_start_dt
            if not overlaps_lunch:
                slots.append((cursor.time(), slot_end.time()))
            cursor = slot_end
        return slots

    @staticmethod
    def _build_event_days(start_date, end_date):
        """Retorna los días de lunes a viernes dentro del rango configurado."""
        days = []
        current = start_date
        while current <= end_date:
            if current.weekday() < 5:
                days.append(current)
            current += timedelta(days=1)
        return days

    @staticmethod
    def _times_overlap(start_a, end_a, start_b, end_b):
        return start_a < end_b and end_a > start_b

    @staticmethod
    def _replace_rooms(config, room_data, existing_rooms):
        rooms_by_name = defaultdict(list)
        for room in existing_rooms:
            rooms_by_name[room.nombre_sala].append(room)

        rooms = []
        new_rooms = []
        for room_data_item in room_data:
            matching_rooms = rooms_by_name[room_data_item["nombre_sala"]]
            if matching_rooms:
                room = matching_rooms.pop(0)
                if room.capacidad != room_data_item["capacidad"]:
                    room.capacidad = room_data_item["capacidad"]
                    room.save(update_fields=["capacidad"])
            else:
                room = Sala(
                    id_conferencia=config,
                    nombre_sala=room_data_item["nombre_sala"],
                    capacidad=room_data_item["capacidad"],
                )
                new_rooms.append(room)
            rooms.append(room)

        stale_room_ids = [
            room.pk
            for remaining_rooms in rooms_by_name.values()
            for room in remaining_rooms
        ]
        if stale_room_ids:
            Sala.objects.filter(pk__in=stale_room_ids).delete()
        if new_rooms:
            Sala.objects.bulk_create(new_rooms)

        return rooms

    @classmethod
    def generate(cls, validated_data):
        started = perf_time.perf_counter()

        with transaction.atomic():
            config_fields = (
                "fecha_inicio_evento_lunes",
                "fecha_fin_evento_viernes",
                "duracion_ponencia_minutos",
                "hora_inicio_jornada",
                "hora_fin_jornada",
                "hora_inicio_almuerzo",
                "hora_fin_almuerzo",
            )
            config_values = {
                field: validated_data[field] for field in config_fields
            }
            config_id = validated_data.get("config_id")
            existing_rooms = []

            if config_id is None:
                config = ConferenciaConfig.objects.create(**config_values)
            else:
                try:
                    config = ConferenciaConfig.objects.select_for_update().get(
                        pk=config_id
                    )
                except ConferenciaConfig.DoesNotExist as error:
                    raise NotFound(
                        "La configuración de agenda indicada no existe."
                    ) from error

                sessions = list(
                    AgendaSesion.objects.select_for_update().filter(
                        sala__id_conferencia=config
                    )
                )
                if any(session.agenda_publicada for session in sessions):
                    raise PublishedScheduleConflict()

                if sessions:
                    AgendaSesion.objects.filter(
                        pk__in=[session.pk for session in sessions]
                    ).delete()

                existing_rooms = list(
                    Sala.objects.select_for_update()
                    .filter(id_conferencia=config)
                    .order_by("id_sala")
                )
                for field, value in config_values.items():
                    setattr(config, field, value)
                config.save(update_fields=list(config_values))

            if config_id is None:
                salas = Sala.objects.bulk_create(
                    [
                        Sala(
                            id_conferencia=config,
                            nombre_sala=sala_data["nombre_sala"],
                            capacidad=sala_data["capacidad"],
                        )
                        for sala_data in validated_data["salas"]
                    ]
                )
            else:
                salas = cls._replace_rooms(
                    config, validated_data["salas"], existing_rooms
                )

            articles = list(
                Article.objects.filter(
                    status=ArticleStatus.AVAL_PRESENTACION,
                    is_enabled=True,
                )
                .exclude(agenda_session__isnull=False)
                .select_related("thematic_line", "responsible_author")
                .prefetch_related("coauthors")
                .order_by("thematic_line__name", "id")
            )

            days = cls._build_event_days(
                config.fecha_inicio_evento_lunes,
                config.fecha_fin_evento_viernes,
            )
            daily_slots = cls._build_daily_slots(
                config.hora_inicio_jornada,
                config.hora_fin_jornada,
                config.hora_inicio_almuerzo,
                config.hora_fin_almuerzo,
                config.duracion_ponencia_minutos,
            )

            # Agrupar artículos por línea temática para afinidad por sala
            grouped_by_line = defaultdict(list)
            for article in articles:
                grouped_by_line[article.thematic_line.name].append(article)

            ordered_lines = sorted(grouped_by_line.keys())
            line_preferred_room_idx = {
                line_name: idx % len(salas)
                for idx, line_name in enumerate(ordered_lines)
            }

            # Estructuras en memoria para garantizar O(1)/O(k) en colisiones
            occupied_room_slots = set()  # (sala_id, day, hora_inicio)
            author_day_intervals = defaultdict(list)  # (email_lower, day) -> [(start, end)]

            sessions_to_create = []
            unscheduled_articles = []

            for line_name in ordered_lines:
                preferred_idx = line_preferred_room_idx[line_name]
                room_order = [
                    salas[(preferred_idx + offset) % len(salas)]
                    for offset in range(len(salas))
                ]

                for article in grouped_by_line[line_name]:
                    participant_emails = {
                        article.responsible_author.email.strip().lower()
                    }
                    for coauthor in article.coauthors.all():
                        if coauthor.email:
                            participant_emails.add(coauthor.email.strip().lower())

                    placed = False
                    for sala in room_order:
                        if placed:
                            break
                        for day in days:
                            if placed:
                                break
                            for slot_start, slot_end in daily_slots:
                                if (sala.id_sala, day, slot_start) in occupied_room_slots:
                                    continue

                                has_author_collision = any(
                                    cls._times_overlap(slot_start, slot_end, ex_start, ex_end)
                                    for email in participant_emails
                                    for ex_start, ex_end in author_day_intervals[(email, day)]
                                )
                                if has_author_collision:
                                    continue

                                occupied_room_slots.add((sala.id_sala, day, slot_start))
                                for email in participant_emails:
                                    author_day_intervals[(email, day)].append(
                                        (slot_start, slot_end)
                                    )

                                sessions_to_create.append(
                                    AgendaSesion(
                                        articulo=article,
                                        sala=sala,
                                        dia_semana=day,
                                        hora_inicio=slot_start,
                                        hora_fin=slot_end,
                                        agenda_publicada=False,
                                    )
                                )
                                placed = True
                                break

                    if not placed:
                        unscheduled_articles.append(
                            {
                                "article_id": article.id,
                                "title": article.title,
                                "thematic_line": line_name,
                                "reason": "Sin franjas disponibles sin colisión en las salas configuradas.",
                            }
                        )

            created_sessions = AgendaSesion.objects.bulk_create(sessions_to_create)

        # Matriz agrupada por día y sala para consumo directo del wizard FE
        matrix_by_day = defaultdict(lambda: defaultdict(list))
        counts_by_line = defaultdict(int)
        serialized_sessions = AgendaSesionOutputSerializer(created_sessions, many=True).data

        for session_data in serialized_sessions:
            day_key = str(session_data["dia_semana"])
            room_key = session_data["nombre_sala"]
            matrix_by_day[day_key][room_key].append(session_data)
            counts_by_line[session_data["linea_tematica"]] += 1

        schedule_matrix = [
            {
                "dia_semana": day_key,
                "salas": [
                    {
                        "sala_id": room.id_sala,
                        "nombre_sala": room.nombre_sala,
                        "sesiones": rooms_dict.get(room.nombre_sala, []),
                    }
                    for room in salas
                ],
            }
            for day_key, rooms_dict in sorted(matrix_by_day.items())
        ]

        # Resumen cubriendo las 5 líneas temáticas oficiales
        official_lines = list(ThematicLine.objects.order_by("name").values_list("name", flat=True))
        for line_name in counts_by_line:
            if line_name not in official_lines:
                official_lines.append(line_name)

        thematic_line_summary = [
            {
                "thematic_line": line_name,
                "scheduled_count": counts_by_line.get(line_name, 0),
            }
            for line_name in official_lines
        ]

        elapsed_seconds = round(perf_time.perf_counter() - started, 4)
        cache.clear()

        return {
            "config_id": config.id,
            "execution_time_seconds": elapsed_seconds,
            "total_eligible_articles": len(articles),
            "scheduled_count": len(created_sessions),
            "unscheduled_count": len(unscheduled_articles),
            "unscheduled_articles": unscheduled_articles,
            "thematic_line_summary": thematic_line_summary,
            "schedule_matrix": schedule_matrix,
        }


class ScheduleCollisionValidator:
    """
    HU-17 (GCDC-181): Valida en servidor colisiones de sala, almuerzo y ponentes
    antes de persistir una reubicación manual de sesión.
    """

    @staticmethod
    def validate_no_lunch_overlap(config, start_time, end_time):
        if start_time < config.hora_fin_almuerzo and end_time > config.hora_inicio_almuerzo:
            raise ValidationError(
                {"detail": "El horario seleccionado se solapa con la franja de almuerzo."}
            )

    @staticmethod
    def validate_no_room_collision(session_id, target_sala, day, start_time, end_time):
        has_room_collision = AgendaSesion.objects.filter(
            sala=target_sala,
            dia_semana=day,
            hora_inicio__lt=end_time,
            hora_fin__gt=start_time,
        ).exclude(pk=session_id).exists()

        if has_room_collision:
            raise ValidationError(
                {"detail": "La sala ya cuenta con una ponencia asignada en este horario"}
            )

    @staticmethod
    def validate_no_speaker_collision(session, day, start_time, end_time):
        participant_emails = {
            session.articulo.responsible_author.email.strip().lower()
        }
        for coauthor in session.articulo.coauthors.all():
            if coauthor.email:
                participant_emails.add(coauthor.email.strip().lower())

        same_slot_sessions = (
            AgendaSesion.objects.filter(
                dia_semana=day,
                hora_inicio__lt=end_time,
                hora_fin__gt=start_time,
            )
            .exclude(pk=session.pk)
            .select_related("articulo", "articulo__responsible_author")
            .prefetch_related("articulo__coauthors")
        )

        for other in same_slot_sessions:
            other_emails = {other.articulo.responsible_author.email.strip().lower()}
            for coauthor in other.articulo.coauthors.all():
                if coauthor.email:
                    other_emails.add(coauthor.email.strip().lower())

            if not participant_emails.isdisjoint(other_emails):
                raise ValidationError(
                    {
                        "detail": (
                            "Conflicto de ponente: el autor principal o un coautor ya "
                            "tiene otra ponencia asignada en este horario."
                        )
                    }
                )


def reassign_session(session_id, validated_data, actor):
    """
    HU-17 (GCDC-181): Reubica una sesión en transacción atómica validando
    colisiones de almuerzo, sala y ponentes.
    """
    with transaction.atomic():
        session = (
            AgendaSesion.objects.select_for_update()
            .select_related(
                "articulo",
                "articulo__thematic_line",
                "articulo__responsible_author",
                "sala",
                "sala__id_conferencia",
            )
            .prefetch_related("articulo__coauthors")
            .filter(pk=session_id)
            .first()
        )
        if session is None:
            raise NotFound("La sesión de agenda indicada no existe.")

        target_sala = (
            Sala.objects.select_related("id_conferencia")
            .filter(pk=validated_data["sala_id"])
            .first()
        )
        if target_sala is None:
            raise ValidationError({"sala_id": "La sala indicada no existe."})

        day = validated_data["dia_semana"]
        start_time = validated_data["hora_inicio"]
        end_time = validated_data["hora_fin"]

        ScheduleCollisionValidator.validate_no_lunch_overlap(
            target_sala.id_conferencia, start_time, end_time
        )
        ScheduleCollisionValidator.validate_no_room_collision(
            session.pk, target_sala, day, start_time, end_time
        )
        ScheduleCollisionValidator.validate_no_speaker_collision(
            session, day, start_time, end_time
        )

        previous_state = {
            "sala_id": session.sala_id,
            "dia_semana": session.dia_semana.isoformat(),
            "hora_inicio": session.hora_inicio.isoformat(),
            "hora_fin": session.hora_fin.isoformat(),
        }
        session.sala = target_sala
        session.dia_semana = day
        session.hora_inicio = start_time
        session.hora_fin = end_time
        session.save(update_fields=["sala", "dia_semana", "hora_inicio", "hora_fin"])
        ScheduleAuditEvent.objects.create(
            event_type=ScheduleAuditEvent.EventType.SESSION_REASSIGNED,
            actor=actor,
            session=session,
            config=target_sala.id_conferencia,
            details={
                "previous": previous_state,
                "current": {
                    "sala_id": session.sala_id,
                    "dia_semana": session.dia_semana.isoformat(),
                    "hora_inicio": session.hora_inicio.isoformat(),
                    "hora_fin": session.hora_fin.isoformat(),
                },
            },
        )

    cache.clear()
    return AgendaSesionOutputSerializer(session).data


def publish_schedule(actor):
    """
    HU-17 (GCDC-181): Marca agenda_publicada=True en las sesiones de la
    configuración vigente de conferencia e invalida la caché pública.
    """
    with transaction.atomic():
        config = ConferenciaConfig.objects.order_by("-id").first()
        if config is None:
            raise ValidationError(
                {"detail": "No existe una configuración de agenda generada para publicar."}
            )

        sessions_qs = AgendaSesion.objects.filter(sala__id_conferencia=config)
        if not sessions_qs.exists():
            raise ValidationError(
                {"detail": "No hay sesiones programadas para publicar."}
            )

        updated_count = sessions_qs.update(agenda_publicada=True)
        ScheduleAuditEvent.objects.create(
            event_type=ScheduleAuditEvent.EventType.SCHEDULE_PUBLISHED,
            actor=actor,
            config=config,
            details={
                "published_sessions": updated_count,
                "previous": {"agenda_publicada": False},
                "current": {"agenda_publicada": True},
            },
        )

    cache.clear()
    return {
        "published": True,
        "config_id": config.id,
        "published_sessions": updated_count,
    }
