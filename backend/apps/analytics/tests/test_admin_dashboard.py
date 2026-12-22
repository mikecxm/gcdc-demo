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
    Decision,
    Evaluation,
    ThematicLine,
    VersionStage,
)
from apps.users.models import Role, RoleName

User = get_user_model()


class AdminDashboardAnalyticsTests(APITestCase):
    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.admin = User.objects.create_user(
            email="admin.analytics@example.test",
            password="Password123!",
            full_name="Admin de analítica",
            affiliation="Universidad QA",
            roles=[RoleName.ADMIN],
        )
        self.committee = User.objects.create_user(
            email="committee.analytics@example.test",
            password="Password123!",
            full_name="Comité de analítica",
            affiliation="Universidad QA",
            roles=[RoleName.COMITE],
        )
        self.author = User.objects.create_user(
            email="author.analytics@example.test",
            password="Password123!",
            full_name="Autor de analítica",
            affiliation="Universidad QA",
            roles=[RoleName.AUTOR],
        )
        self.line = ThematicLine.objects.create(name="Analítica QA")
        self.url = reverse("admin-dashboard")

    def test_dashboard_requires_admin_or_committee_role(self):
        anonymous_response = self.client.get(self.url)
        self.assertEqual(anonymous_response.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(self.author)
        author_response = self.client.get(self.url)
        self.assertEqual(author_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_and_committee_can_read_admin_dashboard(self):
        for user in (self.admin, self.committee):
            with self.subTest(role=user.roles.first().name):
                self.client.force_authenticate(user)
                response = self.client.get(self.url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)
                self.assertEqual(
                    set(response.data),
                    {
                        "generated_at",
                        "editorial_status_distribution",
                        "articles_by_thematic_line",
                        "evaluation_progress",
                    },
                )

    def test_dashboard_aggregates_statuses_lines_and_initial_evaluations(self):
        postulated = self.create_article("Postulado", ArticleStatus.POSTULADO)
        in_review = self.create_article("En revisión", ArticleStatus.EN_REVISION)
        self.create_article("Aceptado", ArticleStatus.ACEPTADO)
        self.create_article("Aval para presentación", ArticleStatus.AVAL_PRESENTACION)
        self.create_article("Aval para publicación", ArticleStatus.AVAL_PUBLICACION)
        self.create_article(
            "Deshabilitado",
            ArticleStatus.DESHABILITADO,
            is_enabled=False,
        )

        self.add_evaluations(in_review, count=2)
        self.add_evaluations(postulated, count=1)

        self.client.force_authenticate(self.admin)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        status_counts = {
            entry["status"]: entry["count"]
            for entry in response.data["editorial_status_distribution"]
        }
        self.assertEqual(status_counts[ArticleStatus.POSTULADO], 1)
        self.assertEqual(status_counts[ArticleStatus.EN_REVISION], 1)
        self.assertEqual(status_counts[ArticleStatus.ACEPTADO], 1)
        self.assertEqual(status_counts[ArticleStatus.AVAL_PRESENTACION], 1)
        self.assertEqual(status_counts[ArticleStatus.AVAL_PUBLICACION], 1)
        self.assertEqual(status_counts[ArticleStatus.DESHABILITADO], 1)

        line_metrics = {
            entry["thematic_line_id"]: entry
            for entry in response.data["articles_by_thematic_line"]
        }
        self.assertEqual(
            line_metrics[self.line.id],
            {
                "thematic_line_id": self.line.id,
                "thematic_line": self.line.name,
                "postulated_count": 1,
                "accepted_count": 3,
            },
        )
        self.assertEqual(
            response.data["evaluation_progress"],
            {"expected_total": 6, "completed_total": 3},
        )

    def create_article(self, title, article_status, is_enabled=True):
        return Article.objects.create(
            title=title,
            abstract="Resumen de prueba.",
            keywords="analítica",
            thematic_line=self.line,
            responsible_author=self.author,
            status=article_status,
            is_enabled=is_enabled,
        )

    def add_evaluations(self, article, count):
        version = ArticleVersion.objects.create(
            article=article,
            version_number=1,
            stage=VersionStage.INICIAL,
            pdf_url="https://example.test/article.pdf",
        )
        for index in range(count):
            reviewer = User.objects.create_user(
                email=f"reviewer-{article.id}-{index}@example.test",
                password="Password123!",
                full_name=f"Jurado {index}",
                affiliation="Universidad QA",
                roles=[RoleName.COMITE],
            )
            assignment = ArticleReviewer.objects.create(
                article=article,
                reviewer=reviewer,
            )
            Evaluation.objects.create(
                version=version,
                assignment=assignment,
                originality_score=Decimal("4.0"),
                technical_quality_score=Decimal("4.0"),
                relevance_score=Decimal("4.0"),
                comments="Evaluación de prueba.",
                decision=Decision.ACEPTADO,
            )
