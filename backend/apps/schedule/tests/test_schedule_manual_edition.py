from datetime import date, time

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.conferences.models import Article, ArticleStatus, CoAuthor, ThematicLine
from apps.schedule.models import (
    AgendaSesion,
    ConferenciaConfig,
    Sala,
    ScheduleAuditEvent,
)
from apps.users.models import Role, RoleName

User = get_user_model()


class ScheduleManualEditionTests(APITestCase):
    """
    Pruebas QA para GCDC-181 (HU-17):
    - Reasignación manual PATCH /api/v1/schedule/sessions/<id>/reassign/
    - Publicación oficial POST /api/v1/schedule/publish/
    """

    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.comite_user = User.objects.create_user(
            email="comite.hu17@univalle.edu.co",
            password="Password123!",
            full_name="Comité HU17",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.author_user = User.objects.create_user(
            email="autor.hu17@univalle.edu.co",
            password="Password123!",
            full_name="Autor HU17",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.second_author = User.objects.create_user(
            email="autor2.hu17@univalle.edu.co",
            password="Password123!",
            full_name="Segundo Autor HU17",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )

        self.line = ThematicLine.objects.order_by("id").first() or ThematicLine.objects.create(
            name="Inteligencia Artificial"
        )
        self.config = ConferenciaConfig.objects.create(
            fecha_inicio_evento_lunes=date(2026, 11, 30),
            fecha_fin_evento_viernes=date(2026, 12, 4),
            duracion_ponencia_minutos=45,
            hora_inicio_jornada=time(8, 0),
            hora_fin_jornada=time(18, 0),
            hora_inicio_almuerzo=time(12, 0),
            hora_fin_almuerzo=time(14, 0),
        )
        self.sala_a = Sala.objects.create(
            id_conferencia=self.config, nombre_sala="Sala A", capacidad=80
        )
        self.sala_b = Sala.objects.create(
            id_conferencia=self.config, nombre_sala="Sala B", capacidad=60
        )

        self.art1 = Article.objects.create(
            title="Ponencia Uno",
            abstract="Resumen uno",
            keywords="uno",
            thematic_line=self.line,
            responsible_author=self.author_user,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        self.art2 = Article.objects.create(
            title="Ponencia Dos",
            abstract="Resumen dos",
            keywords="dos",
            thematic_line=self.line,
            responsible_author=self.second_author,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        CoAuthor.objects.create(
            article=self.art2,
            full_name="Coautor Compartido",
            email="coautor.hu17@univalle.edu.co",
            affiliation="Univalle",
        )
        self.art3 = Article.objects.create(
            title="Ponencia Tres",
            abstract="Resumen tres",
            keywords="tres",
            thematic_line=self.line,
            responsible_author=self.comite_user,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        CoAuthor.objects.create(
            article=self.art3,
            full_name="Coautor Compartido",
            email="coautor.hu17@univalle.edu.co",
            affiliation="Univalle",
        )

        self.session1 = AgendaSesion.objects.create(
            articulo=self.art1,
            sala=self.sala_a,
            dia_semana=date(2026, 11, 30),
            hora_inicio=time(8, 0),
            hora_fin=time(8, 45),
        )
        self.session2 = AgendaSesion.objects.create(
            articulo=self.art2,
            sala=self.sala_b,
            dia_semana=date(2026, 11, 30),
            hora_inicio=time(9, 0),
            hora_fin=time(9, 45),
        )
        self.session3 = AgendaSesion.objects.create(
            articulo=self.art3,
            sala=self.sala_a,
            dia_semana=date(2026, 11, 30),
            hora_inicio=time(10, 0),
            hora_fin=time(10, 45),
        )

    def test_reassign_room_collision_returns_400(self):
        """Mover una sesión a una sala ocupada en el mismo horario retorna 400."""
        self.client.force_authenticate(user=self.comite_user)
        url = reverse("schedule-session-reassign", kwargs={"session_id": self.session2.id})
        response = self.client.patch(
            url,
            {
                "sala_id": self.sala_a.id_sala,
                "dia_semana": "2026-11-30",
                "hora_inicio": "08:00:00",
                "hora_fin": "08:45:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            response.data["detail"],
            "La sala ya cuenta con una ponencia asignada en este horario",
        )
        self.session2.refresh_from_db()
        self.assertEqual(self.session2.sala_id, self.sala_b.id_sala)
        self.assertEqual(self.session2.hora_inicio, time(9, 0))
        self.assertFalse(ScheduleAuditEvent.objects.exists())

    def test_reassign_speaker_collision_returns_400(self):
        """Mover una sesión con coautor compartido al mismo bloque en otra sala retorna 400."""
        self.client.force_authenticate(user=self.comite_user)
        url = reverse("schedule-session-reassign", kwargs={"session_id": self.session3.id})
        response = self.client.patch(
            url,
            {
                "sala_id": self.sala_a.id_sala,
                "dia_semana": "2026-11-30",
                "hora_inicio": "09:00:00",
                "hora_fin": "09:45:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Conflicto de ponente", response.data["detail"])
        self.session3.refresh_from_db()
        self.assertEqual(self.session3.hora_inicio, time(10, 0))
        self.assertFalse(ScheduleAuditEvent.objects.exists())

    def test_reassign_lunch_overlap_returns_400(self):
        """Mover una sesión a la franja de almuerzo retorna 400."""
        self.client.force_authenticate(user=self.comite_user)
        url = reverse("schedule-session-reassign", kwargs={"session_id": self.session1.id})
        response = self.client.patch(
            url,
            {
                "sala_id": self.sala_a.id_sala,
                "dia_semana": "2026-11-30",
                "hora_inicio": "12:15:00",
                "hora_fin": "13:00:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("almuerzo", response.data["detail"])

    def test_reassign_success_returns_200(self):
        """Reubicación válida el mismo día actualiza datos y registra auditoría."""
        self.client.force_authenticate(user=self.comite_user)
        url = reverse("schedule-session-reassign", kwargs={"session_id": self.session1.id})
        response = self.client.patch(
            url,
            {
                "sala_id": self.sala_b.id_sala,
                "dia_semana": "2026-11-30",
                "hora_inicio": "14:00:00",
                "hora_fin": "14:45:00",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.session1.refresh_from_db()
        self.assertEqual(self.session1.sala_id, self.sala_b.id_sala)
        self.assertEqual(self.session1.dia_semana, date(2026, 11, 30))
        self.assertEqual(self.session1.hora_inicio, time(14, 0))
        audit_event = ScheduleAuditEvent.objects.get(
            event_type=ScheduleAuditEvent.EventType.SESSION_REASSIGNED
        )
        self.assertEqual(audit_event.actor, self.comite_user)
        self.assertEqual(audit_event.session, self.session1)
        self.assertEqual(audit_event.details["previous"]["sala_id"], self.sala_a.id_sala)
        self.assertEqual(audit_event.details["current"]["sala_id"], self.sala_b.id_sala)

    def test_publish_requires_committee_or_admin_and_marks_published(self):
        """La agenda no es pública hasta publicar y el evento queda auditado."""
        publish_url = reverse("schedule-publish")
        public_url = reverse("schedule-public")

        unpublished = self.client.get(public_url)
        self.assertEqual(unpublished.status_code, status.HTTP_200_OK)
        self.assertEqual(unpublished.data["publication"]["status"], "unpublished")
        self.assertEqual(unpublished.data["sessions"], [])

        self.client.force_authenticate(user=self.author_user)
        forbidden = self.client.post(publish_url, {}, format="json")
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(ScheduleAuditEvent.objects.exists())

        self.client.force_authenticate(user=self.comite_user)
        ok = self.client.post(publish_url, {}, format="json")
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        self.assertTrue(ok.data["published"])
        self.assertEqual(ok.data["published_sessions"], 3)
        self.assertFalse(AgendaSesion.objects.filter(agenda_publicada=False).exists())
        public = self.client.get(public_url)
        self.assertEqual(public.status_code, status.HTTP_200_OK)
        self.assertEqual(public.data["publication"]["status"], "published")
        self.assertEqual(public.data["total_sessions"], 3)
        self.assertEqual(
            {item["paper"]["title"] for item in public.data["sessions"]},
            {self.art1.title, self.art2.title, self.art3.title},
        )
        audit_event = ScheduleAuditEvent.objects.get(
            event_type=ScheduleAuditEvent.EventType.SCHEDULE_PUBLISHED
        )
        self.assertEqual(audit_event.actor, self.comite_user)
        self.assertEqual(audit_event.config, self.config)
        self.assertEqual(audit_event.details["published_sessions"], 3)
