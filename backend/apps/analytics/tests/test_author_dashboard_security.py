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
)
from apps.users.models import Role, RoleName

User = get_user_model()


class AuthorDashboardSecurityTests(APITestCase):
    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author = User.objects.create_user(
            email="author.security@example.test",
            password="Password123!",
            full_name="Autora privada",
            affiliation="Universidad QA",
            roles=[RoleName.AUTOR],
        )
        self.other_author = User.objects.create_user(
            email="other.author.security@example.test",
            password="Password123!",
            full_name="Otro autor",
            affiliation="Universidad QA",
            roles=[RoleName.AUTOR],
        )
        self.line = ThematicLine.objects.create(name="Seguridad de datos QA")
        self.article = Article.objects.create(
            title="Artículo visible de la autora",
            abstract="Resumen de prueba.",
            keywords="seguridad",
            thematic_line=self.line,
            responsible_author=self.author,
            status=ArticleStatus.ACEPTADO,
        )
        self.version = ArticleVersion.objects.create(
            article=self.article,
            version_number=1,
            pdf_url="https://example.test/visible.pdf",
        )

        reviewer_scores = (
            ("5.0", "4.0", "3.0"),
            ("3.0", "4.0", "5.0"),
            ("4.0", "4.0", "4.0"),
        )
        for index, scores in enumerate(reviewer_scores):
            reviewer = User.objects.create_user(
                email=f"assigned-{index}@example.test",
                password="Password123!",
                full_name=f"Jurado asignado {index}",
                affiliation="Universidad QA",
                roles=[RoleName.COMITE],
            )
            assignment = ArticleReviewer.objects.create(
                article=self.article, reviewer=reviewer
            )
            Evaluation.objects.create(
                version=self.version,
                assignment=assignment,
                originality_score=Decimal(scores[0]),
                technical_quality_score=Decimal(scores[1]),
                relevance_score=Decimal(scores[2]),
                comments=f"Comentario confidencial del jurado asignado {index}.",
                decision=Decision.ACEPTADO,
            )

        private_article = Article.objects.create(
            title="Artículo privado de otro autor",
            abstract="Este contenido no debe aparecer en el dashboard.",
            keywords="privado",
            thematic_line=self.line,
            responsible_author=self.other_author,
            status=ArticleStatus.ACEPTADO,
        )
        private_version = ArticleVersion.objects.create(
            article=private_article,
            version_number=1,
            pdf_url="https://example.test/private.pdf",
        )
        private_reviewer = User.objects.create_user(
            email="private.reviewer@example.test",
            password="Password123!",
            full_name="Jurado privado",
            affiliation="Universidad QA",
            roles=[RoleName.COMITE],
        )
        private_assignment = ArticleReviewer.objects.create(
            article=private_article, reviewer=private_reviewer
        )
        Evaluation.objects.create(
            version=private_version,
            assignment=private_assignment,
            originality_score=Decimal("1.0"),
            technical_quality_score=Decimal("1.0"),
            relevance_score=Decimal("1.0"),
            comments="Comentario privado de la evaluación del otro artículo.",
            decision=Decision.ACEPTADO,
        )

        self.dashboard_url = reverse("author-dashboard-metrics")

    def test_author_receives_only_owned_articles_and_assigned_reviewer_averages(self):
        self.client.force_authenticate(user=self.author)

        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_articles"], 1)
        self.assertEqual(
            [article["id"] for article in response.data["articles"]],
            [self.article.id],
        )
        self.assertNotIn("Artículo privado de otro autor", str(response.data))
        self.assertNotIn("Comentario confidencial", str(response.data))
        self.assertNotIn("Comentario privado", str(response.data))

        article_data = response.data["articles"][0]
        self.assertEqual(
            article_data["criteria_averages"],
            {
                "originality": 4.0,
                "technical_quality": 4.0,
                "relevance": 4.0,
            },
        )
        self.assertEqual(
            article_data["evaluation"],
            {
                "originality": {"score": 4.0, "max_score": 5.0},
                "technical_quality": {"score": 4.0, "max_score": 5.0},
                "relevance": {"score": 4.0, "max_score": 5.0},
            },
        )
        self.assertEqual(
            response.data["radar_averages"],
            {
                "originality": 4.0,
                "technical_quality": 4.0,
                "relevance": 4.0,
            },
        )
        self.assertEqual(article_data["feedback"], [])
        self.assertNotIn("comments", article_data)

    def test_non_author_role_cannot_access_author_dashboard(self):
        committee_user = User.objects.create_user(
            email="committee.security@example.test",
            password="Password123!",
            full_name="Miembro del comité",
            affiliation="Universidad QA",
            roles=[RoleName.COMITE],
        )
        self.client.force_authenticate(user=committee_user)

        response = self.client.get(self.dashboard_url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
