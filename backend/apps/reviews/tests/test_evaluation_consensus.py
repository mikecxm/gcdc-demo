from django.contrib.auth import get_user_model
from itertools import product
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connection, connections
from rest_framework.test import APIClient
from apps.conferences.models import ArticleMetadataAudit
from .factories import evaluation_case, vote_payload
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


@pytest.mark.django_db
@pytest.mark.parametrize("votes", list(product(("ACEPTADO", "RECHAZADO"), repeat=3)),
                         ids=lambda votes: "-".join(votes))
def test_all_eight_consensus_permutations(votes):
    version, reviewers = evaluation_case()
    client = APIClient()
    expected = "ACEPTADO" if votes.count("ACEPTADO") >= 2 else "RECHAZADO"
    for index, (reviewer, vote) in enumerate(zip(reviewers, votes), 1):
        client.force_authenticate(reviewer)
        response = client.post(reverse("evaluate-article"), vote_payload(version, vote), format="json")
        assert response.status_code == 201, response.data
        version.article.refresh_from_db()
        state = expected if index == 3 else ArticleStatus.EN_REVISION
        assert response.data["article_status"] == version.article.status == state
        assert response.data["total_evaluations"] == index
        assert Evaluation.objects.filter(version=version).count() == index
        assert version.article.metadata_audits.filter(field_name="status").count() == (index == 3)
    audit = version.article.metadata_audits.get(field_name="status")
    assert (audit.old_value, audit.new_value) == (ArticleStatus.EN_REVISION, expected)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("duplicate", [False, True], ids=["three-reviewers", "duplicate-reviewer"])
def test_concurrent_submissions(duplicate):
    if not connection.features.has_select_for_update:
        pytest.skip("PostgreSQL required to verify row locks; SQLite cannot certify concurrency")
    version, reviewers = evaluation_case()
    barrier = Barrier(3)

    def submit(index):
        try:
            client = APIClient()
            client.force_authenticate(reviewers[0 if duplicate else index])
            barrier.wait(timeout=15)
            return client.post(reverse("evaluate-article"), vote_payload(version), format="json").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=3) as pool:
        codes = list(pool.map(submit, range(3)))
    assert sorted(codes) == ([201, 400, 400] if duplicate else [201, 201, 201])
    version.article.refresh_from_db()
    assert Evaluation.objects.filter(version=version).count() == (1 if duplicate else 3)
    assert version.article.status == (ArticleStatus.EN_REVISION if duplicate else ArticleStatus.ACEPTADO)
    assert ArticleMetadataAudit.objects.filter(article=version.article, field_name="status").count() == (0 if duplicate else 1)


class EvaluateArticleConsensusTests(APITestCase):
    """
    Pruebas de aceptación y QA para GCDC-165 (HU-13):
    Endpoint POST /api/v1/reviews/evaluate/, permiso IsAssignedReviewer
    y regla de consenso por mayoría (2 o más votos de 3).
    """

    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author = User.objects.create_user(
            email="autor.eval@univalle.edu.co",
            password="Password123!",
            full_name="Dr. Autor Evaluado",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.reviewer1 = User.objects.create_user(
            email="jurado1.eval@univalle.edu.co",
            password="Password123!",
            full_name="Dra. Jurado Uno",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.reviewer2 = User.objects.create_user(
            email="jurado2.eval@univalle.edu.co",
            password="Password123!",
            full_name="Dr. Jurado Dos",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.reviewer3 = User.objects.create_user(
            email="jurado3.eval@univalle.edu.co",
            password="Password123!",
            full_name="Dra. Jurado Tres",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.outsider = User.objects.create_user(
            email="outsider.eval@univalle.edu.co",
            password="Password123!",
            full_name="Dr. No Asignado",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )

        self.thematic_line, _ = ThematicLine.objects.get_or_create(
            name="Inteligencia Artificial"
        )
        self.article = Article.objects.create(
            title="Arquitectura de Consenso para Revisión por Pares",
            abstract="Resumen técnico suficientemente amplio para pruebas.",
            keywords="consenso, pares, evaluación",
            thematic_line=self.thematic_line,
            responsible_author=self.author,
            status=ArticleStatus.EN_REVISION,
            is_enabled=True,
        )
        self.version = ArticleVersion.objects.create(
            article=self.article,
            version_number=1,
            pdf_url="https://storage.example.com/articles/v1.pdf",
        )

        for reviewer in (self.reviewer1, self.reviewer2, self.reviewer3):
            ArticleReviewer.objects.create(article=self.article, reviewer=reviewer)

        self.evaluate_url = reverse("evaluate-article")

    def _build_payload(self, decision=Decision.ACEPTADO, **overrides):
        payload = {
            "version_id": self.version.id,
            "originality_score": "4.5",
            "technical_quality_score": "4.0",
            "relevance_score": "5.0",
            "comments": "El manuscrito presenta una metodología sólida y resultados bien validados.",
            "decision": decision,
        }
        payload.update(overrides)
        return payload

    def test_non_assigned_user_receives_403(self):
        """1. Usuario no jurado recibe HTTP 403 Forbidden."""
        self.client.force_authenticate(user=self.outsider)
        response = self.client.post(
            self.evaluate_url, self._build_payload(), format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Evaluation.objects.filter(version=self.version).count(), 0)

    def test_duplicate_vote_returns_400_without_altering_state(self):
        """2. Doble voto del mismo jurado en la misma versión retorna HTTP 400."""
        self.client.force_authenticate(user=self.reviewer1)
        first = self.client.post(
            self.evaluate_url,
            self._build_payload(decision=Decision.ACEPTADO),
            format="json",
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        second = self.client.post(
            self.evaluate_url,
            self._build_payload(decision=Decision.RECHAZADO),
            format="json",
        )
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Evaluation.objects.filter(version=self.version).count(), 1)
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.EN_REVISION)

    def test_consensus_accepted_two_of_three(self):
        """La mayoría de aceptación se aplica al completar los tres votos."""
        votes = [
            (self.reviewer1, Decision.ACEPTADO, ArticleStatus.EN_REVISION),
            (self.reviewer2, Decision.ACEPTADO, ArticleStatus.EN_REVISION),
            (self.reviewer3, Decision.RECHAZADO, ArticleStatus.ACEPTADO),
        ]

        for idx, (reviewer, decision, expected_status) in enumerate(votes, start=1):
            self.client.force_authenticate(user=reviewer)
            response = self.client.post(
                self.evaluate_url,
                self._build_payload(decision=decision),
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.assertEqual(response.data["total_evaluations"], idx)
            self.assertEqual(response.data["article_status"], expected_status)
            self.article.refresh_from_db()
            self.assertEqual(self.article.status, expected_status)

    def test_consensus_rejected_two_of_three(self):
        """La mayoría de rechazo se aplica al completar los tres votos."""
        votes = [
            (self.reviewer1, Decision.RECHAZADO, ArticleStatus.EN_REVISION),
            (self.reviewer2, Decision.RECHAZADO, ArticleStatus.EN_REVISION),
            (self.reviewer3, Decision.ACEPTADO, ArticleStatus.RECHAZADO),
        ]

        for idx, (reviewer, decision, expected_status) in enumerate(votes, start=1):
            self.client.force_authenticate(user=reviewer)
            response = self.client.post(
                self.evaluate_url,
                self._build_payload(decision=decision),
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.assertEqual(response.data["total_evaluations"], idx)
            self.assertEqual(response.data["article_status"], expected_status)
            self.article.refresh_from_db()
            self.assertEqual(self.article.status, expected_status)

    def test_tied_first_two_votes_keep_article_in_review(self):
        votes = [
            (self.reviewer1, Decision.ACEPTADO, ArticleStatus.EN_REVISION),
            (self.reviewer2, Decision.RECHAZADO, ArticleStatus.EN_REVISION),
            (self.reviewer3, Decision.ACEPTADO, ArticleStatus.ACEPTADO),
        ]

        for idx, (reviewer, decision, expected_status) in enumerate(votes, start=1):
            self.client.force_authenticate(user=reviewer)
            response = self.client.post(
                self.evaluate_url,
                self._build_payload(decision=decision),
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.assertEqual(response.data["total_evaluations"], idx)
            self.assertEqual(response.data["article_status"], expected_status)
            self.article.refresh_from_db()
            self.assertEqual(self.article.status, expected_status)

    def test_validation_rejects_invalid_scores_short_comments_and_invalid_decision(self):
        """Validaciones de rangos (1.0-5.0), comentarios >= 30 chars y decisión válida."""
        self.client.force_authenticate(user=self.reviewer1)

        bad_score = self.client.post(
            self.evaluate_url,
            self._build_payload(originality_score="6.0"),
            format="json",
        )
        self.assertEqual(bad_score.status_code, status.HTTP_400_BAD_REQUEST)

        short_comment = self.client.post(
            self.evaluate_url,
            self._build_payload(comments="Muy corto."),
            format="json",
        )
        self.assertEqual(short_comment.status_code, status.HTTP_400_BAD_REQUEST)

        bad_decision = self.client.post(
            self.evaluate_url,
            self._build_payload(decision=Decision.AVALADO),
            format="json",
        )
        self.assertEqual(bad_decision.status_code, status.HTTP_400_BAD_REQUEST)

    def test_my_reviewer_assignments_endpoint(self):
        """GET /api/v1/reviews/assignments/ retorna asignaciones con y sin evaluación."""
        assignments_url = reverse("reviewer-assignments")
        self.client.force_authenticate(user=self.reviewer1)

        before = self.client.get(assignments_url)
        self.assertEqual(before.status_code, status.HTTP_200_OK)
        self.assertEqual(len(before.data), 1)
        self.assertEqual(before.data[0]["article_id"], self.article.id)
        self.assertEqual(before.data[0]["version_id"], self.version.id)
        self.assertIsNone(before.data[0]["evaluation"])
        self.assertFalse(before.data[0]["has_evaluated"])

        self.client.post(
            self.evaluate_url,
            self._build_payload(decision=Decision.ACEPTADO),
            format="json",
        )

        after = self.client.get(assignments_url)
        self.assertEqual(after.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(after.data[0]["evaluation"])
        self.assertEqual(after.data[0]["evaluation"]["decision"], Decision.ACEPTADO)
        self.assertTrue(after.data[0]["has_evaluated"])

        later_version = ArticleVersion.objects.create(
            article=self.article,
            version_number=2,
            pdf_url="https://storage.example.com/articles/v2.pdf",
        )
        after_later_version = self.client.get(assignments_url)
        self.assertEqual(after_later_version.status_code, status.HTTP_200_OK)
        self.assertEqual(after_later_version.data[0]["version_id"], later_version.id)
        # HU-14 conserva el dictamen previo aunque exista una versión posterior.
        previous_evaluation = after_later_version.data[0]["evaluation"]
        self.assertIsNotNone(previous_evaluation)
        self.assertEqual(previous_evaluation["id"], after.data[0]["evaluation"]["id"])
        self.assertEqual(previous_evaluation["version_id"], self.version.id)
        self.assertEqual(previous_evaluation["decision"], Decision.ACEPTADO)
        self.assertEqual(Evaluation.objects.filter(version__article=self.article).count(), 1)
        self.assertTrue(after_later_version.data[0]["has_evaluated"])

    def test_article_evaluations_summary_endpoint(self):
        """GET /api/v1/reviews/articles/<id>/evaluations/summary/ reporta progreso y veredicto."""
        summary_url = reverse(
            "article-evaluations-summary", kwargs={"article_id": self.article.id}
        )
        self.client.force_authenticate(user=self.author)

        initial = self.client.get(summary_url)
        self.assertEqual(initial.status_code, status.HTTP_200_OK)
        self.assertEqual(initial.data["assigned_count"], 3)
        self.assertEqual(initial.data["completed_count"], 0)
        self.assertIsNone(initial.data["verdict"])

        for reviewer, decision in [
            (self.reviewer1, Decision.ACEPTADO),
            (self.reviewer2, Decision.RECHAZADO),
            (self.reviewer3, Decision.ACEPTADO),
        ]:
            self.client.force_authenticate(user=reviewer)
            self.client.post(
                self.evaluate_url,
                self._build_payload(decision=decision),
                format="json",
            )

        self.client.force_authenticate(user=self.author)
        final = self.client.get(summary_url)
        self.assertEqual(final.status_code, status.HTTP_200_OK)
        self.assertEqual(final.data["completed_count"], 3)
        self.assertEqual(final.data["verdict"], ArticleStatus.ACEPTADO)
        self.assertEqual(final.data["article_status"], ArticleStatus.ACEPTADO)
