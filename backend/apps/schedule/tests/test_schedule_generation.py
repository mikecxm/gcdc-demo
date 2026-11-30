from datetime import date, time

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.conferences.models import (
    Article,
    ArticleStatus,
    CoAuthor,
    ThematicLine,
)
from apps.schedule.models import AgendaSesion, ConferenciaConfig, Sala
from apps.users.models import Role, RoleName

User = get_user_model()


class ScheduleGenerationTests(APITestCase):
    """
    Pruebas de BD + BE para HU-16 (GCDC-21):
    - Restricción unique_room_day_time_session y borrado en cascada de Sala.
    - Control de acceso 403 para usuarios sin rol COMITE.
    - Generación inteligente sin colisiones de sala ni autor/coautor,
      excluyendo almuerzo, filtrando AVAL_PRESENTACION y <= 8s.
    """

    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.comite_user = User.objects.create_user(
            email="comite.agenda@univalle.edu.co",
            password="Password123!",
            full_name="Dra. Comité Agenda",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.author_user = User.objects.create_user(
            email="autor.agenda@univalle.edu.co",
            password="Password123!",
            full_name="Dr. Autor Principal",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.admin_user = User.objects.create_user(
            email="admin.agenda@univalle.edu.co",
            password="Password123!",
            full_name="Admin Agenda",
            affiliation="Universidad del Valle",
            roles=[RoleName.ADMIN],
        )
        self.second_author = User.objects.create_user(
            email="autor2.agenda@univalle.edu.co",
            password="Password123!",
            full_name="Dra. Segunda Autora",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )

        existing_lines = list(ThematicLine.objects.order_by("id")[:5])
        if len(existing_lines) == 5:
            self.line_names = [line.name for line in existing_lines]
            self.lines = {line.name: line for line in existing_lines}
        else:
            self.line_names = [
                "Inteligencia Artificial",
                "Ingeniería de Software",
                "Ciencia de Datos",
                "Ciberseguridad",
                "Sistemas Distribuidos",
            ]
            self.lines = {
                name: ThematicLine.objects.get_or_create(name=name)[0]
                for name in self.line_names
            }

        self.generate_url = reverse("schedule-generate")

    def _create_article(self, title, line_name, author, article_status, coauthor_emails=None):
        article = Article.objects.create(
            title=title,
            abstract="Resumen técnico para pruebas de generación de agenda.",
            keywords="agenda, ponencia, congreso",
            thematic_line=self.lines[line_name],
            responsible_author=author,
            status=article_status,
            is_enabled=True,
        )
        for idx, email in enumerate(coauthor_emails or [], start=1):
            CoAuthor.objects.create(
                article=article,
                full_name=f"Coautor {idx}",
                email=email,
                affiliation="Universidad del Valle",
            )
        return article

    def _valid_payload(self):
        return {
            "fecha_inicio_evento_lunes": "2026-11-30",
            "fecha_fin_evento_viernes": "2026-12-04",
            "duracion_ponencia_minutos": 45,
            "hora_inicio_jornada": "08:00:00",
            "hora_fin_jornada": "18:00:00",
            "hora_inicio_almuerzo": "12:00:00",
            "hora_fin_almuerzo": "14:00:00",
            "salas": [
                {"nombre_sala": "Auditorio Principal", "capacidad": 120},
                {"nombre_sala": "Sala B", "capacidad": 60},
            ],
        }

    def test_unique_room_day_time_constraint_and_cascade_delete(self):
        """1. UniqueConstraint (sala, dia_semana, hora_inicio) y CASCADE al borrar Sala."""
        config = ConferenciaConfig.objects.create(
            fecha_inicio_evento_lunes=date(2026, 11, 30),
            fecha_fin_evento_viernes=date(2026, 12, 4),
            duracion_ponencia_minutos=45,
            hora_inicio_jornada=time(8, 0),
            hora_fin_jornada=time(18, 0),
            hora_inicio_almuerzo=time(12, 0),
            hora_fin_almuerzo=time(14, 0),
        )
        sala = Sala.objects.create(
            id_conferencia=config,
            nombre_sala="Sala 101",
            capacidad=50,
        )
        art1 = self._create_article(
            "Artículo Uno",
            self.line_names[0],
            self.author_user,
            ArticleStatus.AVAL_PRESENTACION,
        )
        art2 = self._create_article(
            "Artículo Dos",
            self.line_names[2],
            self.second_author,
            ArticleStatus.AVAL_PRESENTACION,
        )

        AgendaSesion.objects.create(
            articulo=art1,
            sala=sala,
            dia_semana=date(2026, 11, 30),
            hora_inicio=time(8, 0),
            hora_fin=time(8, 45),
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AgendaSesion.objects.create(
                    articulo=art2,
                    sala=sala,
                    dia_semana=date(2026, 11, 30),
                    hora_inicio=time(8, 0),
                    hora_fin=time(8, 45),
                )

        self.assertEqual(AgendaSesion.objects.count(), 1)
        sala.delete()
        self.assertEqual(AgendaSesion.objects.count(), 0)

    def test_non_committee_user_receives_403(self):
        """2. Usuarios sin rol COMITE (AUTOR / ADMIN sin COMITE) reciben HTTP 403."""
        for user in (self.author_user, self.admin_user):
            self.client.force_authenticate(user=user)
            response = self.client.post(
                self.generate_url,
                self._valid_payload(),
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=None)
        unauth = self.client.post(self.generate_url, self._valid_payload(), format="json")
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_schedule_generation_rules_and_performance(self):
        """
        3. Generación exitosa:
        - Solo artículos AVAL_PRESENTACION
        - Cero colisiones de sala
        - Cero colisiones de autor/coautor en franjas simultáneas
        - Cero sesiones durante el almuerzo [12:00, 14:00)
        - Tiempo <= 8.0 segundos
        """
        # Mismo autor en dos líneas temáticas distintas -> podrían ir a salas distintas;
        # el motor debe impedir que queden en el mismo bloque horario.
        a1 = self._create_article(
            "IA Aplicada",
            self.line_names[0],
            self.author_user,
            ArticleStatus.AVAL_PRESENTACION,
            coauthor_emails=["coautor.compartido@univalle.edu.co"],
        )
        a2 = self._create_article(
            "Software Seguro",
            self.line_names[1],
            self.second_author,
            ArticleStatus.AVAL_PRESENTACION,
            coauthor_emails=["coautor.compartido@univalle.edu.co"],
        )
        a3 = self._create_article(
            "Redes y Datos",
            self.line_names[2],
            self.author_user,
            ArticleStatus.AVAL_PRESENTACION,
        )
        # Artículos NO elegibles (no deben programarse)
        self._create_article(
            "Solo Aceptado sin Aval",
            self.line_names[3],
            self.second_author,
            ArticleStatus.ACEPTADO,
        )
        self._create_article(
            "En Revisión",
            self.line_names[4],
            self.second_author,
            ArticleStatus.EN_REVISION,
        )

        self.client.force_authenticate(user=self.comite_user)
        response = self.client.post(
            self.generate_url,
            self._valid_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertLessEqual(response.data["execution_time_seconds"], 8.0)
        self.assertEqual(response.data["total_eligible_articles"], 3)
        self.assertEqual(response.data["scheduled_count"], 3)
        self.assertEqual(response.data["unscheduled_count"], 0)
        self.assertEqual(len(response.data["thematic_line_summary"]), 5)

        sessions = list(
            AgendaSesion.objects.select_related(
                "articulo", "articulo__responsible_author", "sala"
            ).prefetch_related("articulo__coauthors")
        )
        self.assertEqual(len(sessions), 3)
        self.assertEqual({s.articulo_id for s in sessions}, {a1.id, a2.id, a3.id})

        # Verificar cero colisiones de sala y cero sesiones en almuerzo [12:00, 14:00)
        room_slots = set()
        lunch_start = time(12, 0)
        lunch_end = time(14, 0)
        for s in sessions:
            key = (s.sala_id, s.dia_semana, s.hora_inicio)
            self.assertNotIn(key, room_slots)
            room_slots.add(key)

            overlaps_lunch = s.hora_inicio < lunch_end and s.hora_fin > lunch_start
            self.assertFalse(overlaps_lunch)

        # Verificar cero colisiones de autor/coautor en el mismo día y franja horaria
        for i in range(len(sessions)):
            for j in range(i + 1, len(sessions)):
                s1, s2 = sessions[i], sessions[j]
                if s1.dia_semana != s2.dia_semana:
                    continue
                if not (s1.hora_inicio < s2.hora_fin and s1.hora_fin > s2.hora_inicio):
                    continue

                emails1 = {s1.articulo.responsible_author.email.lower()} | {
                    c.email.lower() for c in s1.articulo.coauthors.all()
                }
                emails2 = {s2.articulo.responsible_author.email.lower()} | {
                    c.email.lower() for c in s2.articulo.coauthors.all()
                }
                self.assertTrue(
                    emails1.isdisjoint(emails2),
                    f"Colisión de autor/coautor detectada entre {s1} y {s2}: {emails1 & emails2}",
                )
