from datetime import date, time

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.conferences.models import Article, ArticleStatus, CoAuthor, ThematicLine
from apps.schedule.models import AgendaSesion, ConferenciaConfig, Sala
from apps.users.models import Role, RoleName

User = get_user_model()


class PublicScheduleTests(APITestCase):
    """
    Pruebas QA para GCDC-185 y GCDC-186 (HU-18):
    - Endpoint público GET /api/v1/schedule/public/ con AllowAny.
    - Retorna estado unpublished y sessions=[] cuando no hay sesiones publicadas.
    - Filtros ?day=YYYY-MM-DD y ?room_id=X.
    - Caché de 5 minutos manteniendo respuestas rápidas sin consultas extra.
    """

    def setUp(self):
        cache.clear()
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author = User.objects.create_user(
            email="autor.hu18@univalle.edu.co",
            password="Password123!",
            full_name="Autor Público",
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
            id_conferencia=self.config, nombre_sala="Auditorio A", capacidad=100
        )
        self.sala_b = Sala.objects.create(
            id_conferencia=self.config, nombre_sala="Sala B", capacidad=50
        )

        self.art1 = Article.objects.create(
            title="Ponencia Pública 1",
            abstract="Resumen público 1",
            keywords="ia, agenda",
            thematic_line=self.line,
            responsible_author=self.author,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        CoAuthor.objects.create(
            article=self.art1,
            full_name="Coautor Público",
            email="coautor.hu18@univalle.edu.co",
            affiliation="Univalle",
        )
        self.art2 = Article.objects.create(
            title="Ponencia Pública 2",
            abstract="Resumen público 2",
            keywords="datos",
            thematic_line=self.line,
            responsible_author=self.author,
            status=ArticleStatus.AVAL_PRESENTACION,
        )

        self.session1 = AgendaSesion.objects.create(
            articulo=self.art1,
            sala=self.sala_a,
            dia_semana=date(2026, 11, 30),
            hora_inicio=time(8, 0),
            hora_fin=time(8, 45),
            agenda_publicada=False,
        )
        self.session2 = AgendaSesion.objects.create(
            articulo=self.art2,
            sala=self.sala_b,
            dia_semana=date(2026, 12, 1),
            hora_inicio=time(9, 0),
            hora_fin=time(9, 45),
            agenda_publicada=False,
        )
        self.public_url = reverse("schedule-public")

    def test_unpublished_schedule_returns_empty_sessions(self):
        """Sin agenda publicada, responde 200 con status unpublished y sessions=[]."""
        response = self.client.get(self.public_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["publication"]["status"], "unpublished")
        self.assertEqual(response.data["total_sessions"], 0)
        self.assertEqual(response.data["sessions"], [])

    def test_published_schedule_filters_and_cache(self):
        """Con agenda publicada, filtra por day/room_id y responde desde caché en hits siguientes."""
        AgendaSesion.objects.update(agenda_publicada=True)

        # Primera llamada (miss de caché)
        res_all = self.client.get(self.public_url)
        self.assertEqual(res_all.status_code, status.HTTP_200_OK)
        self.assertEqual(res_all.data["publication"]["status"], "published")
        self.assertEqual(res_all.data["total_sessions"], 2)

        # Segunda llamada idéntica (hit de caché: 0 queries SQL)
        with self.assertNumQueries(0):
            res_cached = self.client.get(self.public_url)
        self.assertEqual(res_cached.status_code, status.HTTP_200_OK)
        self.assertEqual(res_cached.data["total_sessions"], 2)

        # Filtro por día y sala
        res_filtered = self.client.get(
            self.public_url,
            {"day": "2026-12-01", "room_id": self.sala_b.id_sala},
        )
        self.assertEqual(res_filtered.status_code, status.HTTP_200_OK)
        self.assertEqual(res_filtered.data["total_sessions"], 1)
        self.assertEqual(
            res_filtered.data["sessions"][0]["paper"]["title"],
            "Ponencia Pública 2",
        )
