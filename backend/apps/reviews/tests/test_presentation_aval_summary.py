from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.articles.submission_views import BOGOTA
from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    Conference,
    Decision,
    Evaluation,
    ThematicLine,
    VersionStage,
)
from apps.users.models import Role, RoleName, UserRole

User = get_user_model()


class PresentationAvalSummaryAndAssignmentsTests(TestCase):
    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author = User.objects.create_user(
            email="hu14-summary-author@example.test",
            password="Password123!",
            full_name="Autor HU14",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.other_author = User.objects.create_user(
            email="hu14-summary-other@example.test",
            password="Password123!",
            full_name="Otro Autor",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.reviewers = [
            User.objects.create_user(
                email=f"hu14-summary-reviewer-{i}@example.test",
                password="Password123!",
                full_name=f"Jurado {i}",
                affiliation="Universidad del Valle",
                roles=[RoleName.COMITE],
            )
            for i in range(3)
        ]
        self.article = Article.objects.create(
            title="Artículo aceptado HU-14",
            abstract="Resumen técnico",
            keywords="HU-14, aval",
            thematic_line=ThematicLine.objects.create(name="Línea HU14"),
            responsible_author=self.author,
            status=ArticleStatus.ACEPTADO,
        )
        self.assignments = [
            ArticleReviewer.objects.create(article=self.article, reviewer=rev)
            for rev in self.reviewers
        ]
        self.initial_version = ArticleVersion.objects.create(
            article=self.article,
            version_number=1,
            stage=VersionStage.INICIAL,
            pdf_url="articles/hu14/v1.pdf",
        )
        self.corrected_version = ArticleVersion.objects.create(
            article=self.article,
            version_number=2,
            stage=VersionStage.CORREGIDA_PRESENTACION,
            pdf_url="articles/hu14/v2-correction.pdf",
        )
        Evaluation.objects.create(
            version=self.initial_version,
            assignment=self.assignments[0],
            originality_score="4.5",
            technical_quality_score="4.5",
            relevance_score="4.5",
            comments="Excelente artículo con observaciones menores para presentación.",
            decision=Decision.ACEPTADO,
        )
        today = timezone.now().astimezone(BOGOTA).date()
        self.conference = Conference.objects.create(
            edition_name="Symposia QA HU14",
            submission_deadline=today - timedelta(days=5),
            evaluation_deadline=today - timedelta(days=2),
            presentation_version_deadline=today + timedelta(days=5),
            publication_version_deadline=today + timedelta(days=15),
            event_start_date=today + timedelta(days=10),
            event_end_date=today + timedelta(days=12),
        )
        self.client = APIClient()
        self.summary_url = (
            f"/api/v1/reviews/articles/{self.article.id}/presentation-aval/summary/"
        )
        self.vote_url = "/api/v1/reviews/presentation-aval/"
        self.assignments_url = "/api/v1/reviews/assignments/"

    def test_summary_permissions_and_initial_payload(self):
        # Unauthenticated -> 401
        self.assertEqual(self.client.get(self.summary_url).status_code, 401)

        # Unrelated author -> 403
        self.client.force_authenticate(self.other_author)
        self.assertEqual(self.client.get(self.summary_url).status_code, 403)

        # Non-existent article -> 404
        self.assertEqual(
            self.client.get(
                "/api/v1/reviews/articles/999999/presentation-aval/summary/"
            ).status_code,
            404,
        )

        # Responsible author -> 200
        self.client.force_authenticate(self.author)
        response = self.client.get(self.summary_url)
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertEqual(data["article_id"], self.article.id)
        self.assertEqual(data["article_status"], ArticleStatus.ACEPTADO)
        self.assertTrue(data["is_enabled"])
        self.assertEqual(
            data["presentation_version_deadline"],
            self.conference.presentation_version_deadline.isoformat(),
        )
        self.assertFalse(data["is_deadline_expired"])
        self.assertEqual(data["initial_version"]["version_number"], 1)
        self.assertEqual(data["corrected_version"]["version_number"], 2)
        self.assertTrue(data["has_corrected_version"])
        self.assertEqual(data["total_reviewers"], 3)
        self.assertEqual(data["approved_count"], 0)
        self.assertEqual(data["rejected_count"], 0)
        self.assertEqual(data["pending_count"], 3)
        self.assertIsNone(data["my_approval"])
        self.assertEqual(data["approvals"], [])

    def test_vote_enrichment_x_active_role_and_summary_counts(self):
        # Multi-role reviewer acting explicitly as AUTOR is blocked with 403
        author_role = Role.objects.get(name=RoleName.AUTOR)
        UserRole.objects.get_or_create(user=self.reviewers[0], role=author_role)
        self.client.force_authenticate(self.reviewers[0])
        blocked = self.client.post(
            self.vote_url,
            {
                "article_id": self.article.id,
                "decision": "AVALADO",
                "comments": "Intento desde rol activo autor.",
            },
            format="json",
            HTTP_X_ACTIVE_ROLE="AUTOR",
        )
        self.assertEqual(blocked.status_code, 403)

        # Reviewer 0 votes AVALADO (as COMITE) -> approved_count == 1
        res1 = self.client.post(
            self.vote_url,
            {
                "article_id": self.article.id,
                "decision": "AVALADO",
                "comments": "Correcciones aplicadas correctamente.",
            },
            format="json",
            HTTP_X_ACTIVE_ROLE="COMITE",
        )
        self.assertEqual(res1.status_code, 201)
        self.assertEqual(res1.data["approved_count"], 1)
        self.assertEqual(res1.data["rejected_count"], 0)
        self.assertEqual(res1.data["total_reviewers"], 3)
        self.assertEqual(res1.data["article_status"], ArticleStatus.ACEPTADO)

        # Reviewer 1 votes AVALADO -> consensus 2 of 3 -> AVAL_PRESENTACION
        self.client.force_authenticate(self.reviewers[1])
        res2 = self.client.post(
            self.vote_url,
            {
                "article_id": self.article.id,
                "decision": "AVALADO",
                "comments": "Cumple con los ajustes solicitados.",
            },
            format="json",
        )
        self.assertEqual(res2.status_code, 201)
        self.assertEqual(res2.data["approved_count"], 2)
        self.assertEqual(res2.data["total_reviewers"], 3)
        self.assertEqual(res2.data["article_status"], ArticleStatus.AVAL_PRESENTACION)

        # Summary reflects 2 approved, 1 pending, and reviewer 1's own approval
        summary = self.client.get(self.summary_url)
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.data["approved_count"], 2)
        self.assertEqual(summary.data["pending_count"], 1)
        self.assertEqual(summary.data["my_approval"]["decision"], "AVALADO")
        self.assertEqual(len(summary.data["approvals"]), 2)

    def test_assignments_preserves_hu13_evaluation_and_adds_hu14_fields(self):
        self.client.force_authenticate(self.reviewers[0])
        # Register vote from reviewer 0
        self.client.post(
            self.vote_url,
            {
                "article_id": self.article.id,
                "decision": "NO_AVALADO",
                "comments": "Falta ajustar la tabla de resultados.",
            },
            format="json",
        )

        res = self.client.get(self.assignments_url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)
        item = res.data[0]
        # Preserved HU-13 evaluation from initial_version even though corrected_version is latest
        self.assertTrue(item["has_evaluated"])
        self.assertIsNotNone(item["evaluation"])
        self.assertEqual(item["evaluation"]["version_id"], self.initial_version.id)
        # New HU-14 additive fields
        self.assertEqual(item["initial_version_number"], 1)
        self.assertEqual(item["corrected_version_number"], 2)
        self.assertTrue(item["has_corrected_version"])
        self.assertEqual(item["presentation_aval_approved_count"], 0)
        self.assertEqual(item["presentation_aval_total_reviewers"], 3)
        self.assertEqual(item["my_presentation_aval"], "NO_AVALADO")
