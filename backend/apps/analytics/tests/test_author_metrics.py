from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    CoAuthor,
    Conference,
    Decision,
    Evaluation,
    ThematicLine,
)
from apps.users.models import Role, RoleName

User = get_user_model()


class AuthorMetricsTests(APITestCase):
    """
    Pruebas QA para GCDC-193 (HU-20):
    - HTTP 401 sin autenticación JWT.
    - Aislamiento estricto de datos entre autores.
    - Promedios por criterio (Originalidad, Calidad Técnica, Pertinencia)
      sin exponer comentarios internos.
    - Fechas límite activas desde Conference.
    """

    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author1 = User.objects.create_user(
            email="autor1.hu20@univalle.edu.co",
            password="Password123!",
            full_name="Autor Uno",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.author2 = User.objects.create_user(
            email="autor2.hu20@univalle.edu.co",
            password="Password123!",
            full_name="Autor Dos",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.reviewer = User.objects.create_user(
            email="jurado.hu20@univalle.edu.co",
            password="Password123!",
            full_name="Jurado HU20",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.line = ThematicLine.objects.order_by("id").first() or ThematicLine.objects.create(
            name="Inteligencia Artificial"
        )
        Conference.objects.create(
            edition_name="Symposia 2026",
            submission_deadline=date(2026, 10, 15),
            evaluation_deadline=date(2026, 11, 15),
            presentation_version_deadline=date(2026, 11, 25),
            publication_version_deadline=date(2026, 12, 10),
            event_start_date=date(2026, 11, 30),
            event_end_date=date(2026, 12, 4),
        )

        self.art1 = Article.objects.create(
            title="Artículo de Autor 1",
            abstract="Resumen 1",
            keywords="uno",
            thematic_line=self.line,
            responsible_author=self.author1,
            status=ArticleStatus.ACEPTADO,
        )
        self.ver1 = ArticleVersion.objects.create(
            article=self.art1,
            version_number=1,
            pdf_url="https://example.com/a1.pdf",
        )
        assignment = ArticleReviewer.objects.create(
            article=self.art1, reviewer=self.reviewer
        )
        Evaluation.objects.create(
            version=self.ver1,
            assignment=assignment,
            originality_score=Decimal("4.0"),
            technical_quality_score=Decimal("5.0"),
            relevance_score=Decimal("4.5"),
            comments="Comentario confidencial interno de jurado que no debe filtrarse.",
            decision=Decision.ACEPTADO,
        )

        self.art2 = Article.objects.create(
            title="Artículo de Autor 2",
            abstract="Resumen 2",
            keywords="dos",
            thematic_line=self.line,
            responsible_author=self.author2,
            status=ArticleStatus.POSTULADO,
        )
        CoAuthor.objects.create(
            article=self.art2,
            full_name="Autor Uno Coautor",
            email=self.author1.email,
            affiliation="Univalle",
        )

        self.dashboard_url = reverse("author-dashboard-metrics")

    def test_unauthenticated_request_returns_401(self):
        """Petición sin JWT retorna HTTP 401 Unauthorized."""
        response = self.client.get(self.dashboard_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_author_isolation_and_criteria_averages(self):
        """Cada autor recibe únicamente sus artículos y promedios sin comentarios internos."""
        self.client.force_authenticate(user=self.author1)
        res1 = self.client.get(self.dashboard_url)
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        # art1 (responsible) + art2 (coauthor)
        self.assertEqual(res1.data["total_articles"], 2)
        self.assertEqual(res1.data["radar_averages"]["originality"], 4.0)
        self.assertEqual(res1.data["radar_averages"]["technical_quality"], 5.0)
        self.assertEqual(res1.data["radar_averages"]["relevance"], 4.5)
        self.assertEqual(res1.data["deadlines"]["edition_name"], "Symposia 2026")
        self.assertNotIn("Comentario confidencial", str(res1.data))

        self.client.force_authenticate(user=self.author2)
        res2 = self.client.get(self.dashboard_url)
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.data["total_articles"], 1)
        self.assertEqual(res2.data["articles"][0]["article_id"], self.art2.id)

    def test_articles_without_evaluations_avoid_zero_division(self):
        """Ponencias sin evaluaciones no producen división por cero y retornan 0.0 / None."""
        self.client.force_authenticate(user=self.author2)
        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_articles"], 1)
        self.assertEqual(
            response.data["radar_averages"],
            {"originality": 0.0, "technical_quality": 0.0, "relevance": 0.0},
        )
        article_item = response.data["articles"][0]
        self.assertEqual(article_item["evaluations_count"], 0)
        self.assertIsNone(article_item["criteria_averages"])

    def test_internal_comments_are_excluded_from_response(self):
        """Ningún comentario interno de jurado ni clave 'comments' se expone en el payload."""
        self.client.force_authenticate(user=self.author1)
        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        for article_item in response.data["articles"]:
            self.assertNotIn("comments", article_item)
        self.assertNotIn("Comentario confidencial", str(response.data))
