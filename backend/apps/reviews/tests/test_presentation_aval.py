from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from hashlib import sha256
from threading import Barrier
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest import skipUnless
from unittest.mock import patch

import requests
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, connection
from django.test import LiveServerTestCase, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.articles import storage
from apps.articles.submission_views import BOGOTA
from apps.conferences.models import (
    Article, ArticleReviewer, ArticleStatus, ArticleVersion, Conference,
    PresentationApprovalStatus, PresentacionAval, ThematicLine, VersionStage,
)
from apps.users.models import Role, RoleName, UserRole


class PresentationCaseMixin:
    def setUp(self):
        user_model = get_user_model()
        self.author = user_model.objects.create_user(
            email="author-presentation@example.test", password="Password123!",
            full_name="Autor", affiliation="Universidad",
        )
        role, _ = Role.objects.get_or_create(name=RoleName.AUTOR)
        UserRole.objects.get_or_create(user=self.author, role=role)
        self.reviewers = [
            user_model.objects.create_user(
                email=f"reviewer-presentation-{i}@example.test",
                password="Password123!", full_name=f"Jurado {i}", affiliation="Universidad",
            )
            for i in range(3)
        ]
        self.article = Article.objects.create(
            title="Artículo aceptado", abstract="Resumen", keywords="prueba",
            thematic_line=ThematicLine.objects.create(name="Presentación QA"),
            responsible_author=self.author, status=ArticleStatus.ACEPTADO,
        )
        for reviewer in self.reviewers:
            ArticleReviewer.objects.create(article=self.article, reviewer=reviewer)
        self.version = ArticleVersion.objects.create(
            article=self.article, version_number=1,
            stage=VersionStage.CORREGIDA_PRESENTACION, pdf_url="articles/qa/correction.pdf",
        )
        today = timezone.now().astimezone(BOGOTA).date()
        self.conference = Conference.objects.create(
            edition_name="Conferencia QA", submission_deadline=today,
            evaluation_deadline=today, presentation_version_deadline=today,
            publication_version_deadline=today + timedelta(days=10),
            event_start_date=today + timedelta(days=2),
            event_end_date=today + timedelta(days=3),
        )
        self.client = APIClient()
        self.vote_url = "/api/v1/reviews/presentation-aval/"
        self.correction_url = f"/api/v1/articles/{self.article.pk}/submit-correction/"

    def vote(self, reviewer, decision="AVALADO"):
        self.client.force_authenticate(reviewer)
        return self.client.post(self.vote_url, {
            "article_id": self.article.pk, "decision": decision,
            "comments": "La versión corregida atiende las observaciones técnicas.",
        }, format="json")

    def upload(self, user=None):
        self.client.force_authenticate(user or self.author)
        pdf = SimpleUploadedFile("correction.pdf", b"%PDF-1.4\nQA", "application/pdf")
        return self.client.post(self.correction_url, {"pdf": pdf}, format="multipart")


class CorrectionEndpointTests(PresentationCaseMixin, TestCase):
    def valid_pdf(self):
        return SimpleUploadedFile(
            "correction.pdf", b"%PDF-1.4\nQA", "application/pdf",
        )

    def post_correction(self, pdf, user=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user)
        return client.post(
            self.correction_url, {"pdf": pdf}, format="multipart",
        )

    def assert_rejected_without_upload(self, response, upload_pdf, expected_status):
        self.assertEqual(response.status_code, expected_status)
        self.assertEqual(self.article.versions.count(), 1)
        upload_pdf.assert_not_called()

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_anonymous_cannot_submit_correction(self, upload_pdf):
        response = self.post_correction(self.valid_pdf())

        self.assertIn(response.status_code, (401, 403))
        self.assertEqual(self.article.versions.count(), 1)
        upload_pdf.assert_not_called()

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_non_author_cannot_submit_correction(self, upload_pdf):
        non_author = get_user_model().objects.create_user(
            email="committee-only-presentation@example.test",
            password="Password123!",
            full_name="Miembro de comité",
            affiliation="Universidad",
            roles=[RoleName.COMITE],
        )
        self.assertFalse(non_author.has_role(RoleName.AUTOR))

        response = self.post_correction(self.valid_pdf(), non_author)

        self.assert_rejected_without_upload(response, upload_pdf, 403)

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_non_owner_author_cannot_submit_correction(self, upload_pdf):
        other_author = get_user_model().objects.create_user(
            email="other-author-presentation@example.test",
            password="Password123!",
            full_name="Otro autor",
            affiliation="Universidad",
        )
        author_role, _ = Role.objects.get_or_create(name=RoleName.AUTOR)
        UserRole.objects.get_or_create(user=other_author, role=author_role)
        self.assertTrue(other_author.has_role(RoleName.AUTOR))

        response = self.post_correction(self.valid_pdf(), other_author)

        self.assert_rejected_without_upload(response, upload_pdf, 403)
        self.assertEqual(
            response.data["detail"],
            "Solo el autor responsable puede enviar la corrección.",
        )

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_correction_rejects_invalid_mime_type(self, upload_pdf):
        pdf = SimpleUploadedFile(
            "correction.pdf", b"%PDF-1.4\nQA", "text/plain",
        )

        response = self.post_correction(pdf, self.author)

        self.assert_rejected_without_upload(response, upload_pdf, 400)

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_correction_rejects_invalid_pdf_signature(self, upload_pdf):
        pdf = SimpleUploadedFile(
            "correction.pdf", b"MZ-invalid-pdf", "application/pdf",
        )

        response = self.post_correction(pdf, self.author)

        self.assert_rejected_without_upload(response, upload_pdf, 400)

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_correction_rejects_pdf_over_10mb(self, upload_pdf):
        limit = 10 * 1024 * 1024
        prefix = b"%PDF-1.4\n"
        content = prefix + b"0" * (limit + 1 - len(prefix))
        pdf = SimpleUploadedFile("correction.pdf", content, "application/pdf")
        self.assertEqual(pdf.size, limit + 1)

        response = self.post_correction(pdf, self.author)

        self.assert_rejected_without_upload(response, upload_pdf, 400)

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_correction_accepts_pdf_exactly_10mb(self, upload_pdf):
        limit = 10 * 1024 * 1024
        prefix = b"%PDF-1.4\n"
        content = prefix + b"0" * (limit - len(prefix))
        pdf = SimpleUploadedFile("correction.pdf", content, "application/pdf")
        self.assertEqual(pdf.size, limit)

        response = self.post_correction(pdf, self.author)

        self.assertEqual(response.status_code, 201)
        version = self.article.versions.get(version_number=2)
        self.assertEqual(version.stage, VersionStage.CORREGIDA_PRESENTACION)
        upload_pdf.assert_called_once()
        stored_path, stored_content = upload_pdf.call_args.args
        self.assertEqual(stored_path, f"articles/{self.article.pk}/v2-correction.pdf")
        self.assertEqual(sha256(stored_content).digest(), sha256(content).digest())


class PresentationAvalTests(PresentationCaseMixin, TestCase):
    def test_presentation_aval_persists_comments(self):
        reviewer = self.reviewers[0]
        comment = "La versión corregida atiende la observación sobre resultados."
        assignment = ArticleReviewer.objects.get(
            article=self.article, reviewer=reviewer,
        )
        self.client.force_authenticate(reviewer)

        response = self.client.post(self.vote_url, {
            "article_id": self.article.pk,
            "decision": "AVALADO",
            "comments": comment,
        }, format="json")

        self.assertEqual(response.status_code, 201)
        approval = PresentacionAval.objects.get(
            article=self.article, version=self.version, assignment=assignment,
        )
        self.assertEqual(approval.comments, comment)
        self.assertEqual(approval.status, PresentationApprovalStatus.AVALADO)
        self.assertEqual(approval.article_id, self.article.pk)
        self.assertEqual(approval.version_id, self.version.pk)
        self.assertEqual(approval.assignment.reviewer_id, reviewer.pk)
        self.assertEqual(response.data["comments"], comment)

    def test_presentation_aval_rejects_blank_comments(self):
        reviewer = self.reviewers[0]
        self.client.force_authenticate(reviewer)

        response = self.client.post(self.vote_url, {
            "article_id": self.article.pk,
            "decision": "AVALADO",
            "comments": "",
        }, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertFalse(PresentacionAval.objects.exists())
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)

    def test_presentation_aval_requires_exactly_three_reviewers(self):
        reviewer = self.reviewers[0]
        self.assertTrue(
            ArticleReviewer.objects.filter(
                article=self.article, reviewer=reviewer,
            ).exists()
        )

        ArticleReviewer.objects.get(
            article=self.article, reviewer=self.reviewers[2],
        ).delete()
        self.assertEqual(self.article.reviewer_assignments.count(), 2)
        with self.subTest(assigned_reviewers=2):
            response = self.vote(reviewer)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                response.data,
                ["El artículo debe tener tres jurados asignados."],
            )
            self.assertFalse(PresentacionAval.objects.exists())
            self.assertTrue(
                ArticleReviewer.objects.filter(
                    article=self.article, reviewer=reviewer,
                ).exists()
            )

        ArticleReviewer.objects.create(
            article=self.article, reviewer=self.reviewers[2],
        )
        extra_reviewer = get_user_model().objects.create_user(
            email="extra-reviewer-presentation@example.test",
            password="Password123!",
            full_name="Jurado adicional",
            affiliation="Universidad",
            roles=[RoleName.COMITE],
        )
        ArticleReviewer.objects.create(
            article=self.article, reviewer=extra_reviewer,
        )
        self.assertEqual(self.article.reviewer_assignments.count(), 4)
        with self.subTest(assigned_reviewers=4):
            response = self.vote(reviewer)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(
                response.data,
                ["El artículo debe tener tres jurados asignados."],
            )
            self.assertFalse(PresentacionAval.objects.exists())
            self.assertTrue(
                ArticleReviewer.objects.filter(
                    article=self.article, reviewer=reviewer,
                ).exists()
            )

    def test_no_avalado_then_two_avalados_reaches_consensus(self):
        decisions = [
            ("NO_AVALADO", ArticleStatus.ACEPTADO),
            ("AVALADO", ArticleStatus.ACEPTADO),
            ("AVALADO", ArticleStatus.AVAL_PRESENTACION),
        ]
        for reviewer, (decision, expected_status) in zip(self.reviewers, decisions):
            response = self.vote(reviewer, decision)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.data["article_status"], expected_status)
            self.article.refresh_from_db()
            self.assertEqual(self.article.status, expected_status)

        self.assertEqual(self.article.status, ArticleStatus.AVAL_PRESENTACION)
        approvals = PresentacionAval.objects.filter(
            article=self.article, version=self.version,
        ).select_related("assignment")
        self.assertEqual(approvals.count(), 3)
        self.assertEqual(
            {
                approval.assignment.reviewer_id: approval.status
                for approval in approvals
            },
            {
                self.reviewers[0].pk: PresentationApprovalStatus.NO_AVALADO,
                self.reviewers[1].pk: PresentationApprovalStatus.AVALADO,
                self.reviewers[2].pk: PresentationApprovalStatus.AVALADO,
            },
        )

    def test_two_positive_votes_grant_approval_before_third_vote(self):
        self.assertEqual(self.vote(self.reviewers[0]).status_code, 201)
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)
        start = perf_counter()
        response = self.vote(self.reviewers[1])
        elapsed_ms = (perf_counter() - start) * 1000
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["article_status"], ArticleStatus.AVAL_PRESENTACION)
        self.assertEqual(PresentacionAval.objects.count(), 2)
        self.assertLess(elapsed_ms, 400)
        # El tercer jurado puede completar su voto tras alcanzarse el consenso.
        self.assertEqual(self.vote(self.reviewers[2], "NO_AVALADO").status_code, 201)
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.AVAL_PRESENTACION)

    def test_two_negative_votes_do_not_grant_approval(self):
        for reviewer in self.reviewers[:2]:
            self.assertEqual(self.vote(reviewer, "NO_AVALADO").status_code, 201)
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)

    def test_duplicate_vote_returns_400_even_after_consensus(self):
        self.vote(self.reviewers[0])
        self.vote(self.reviewers[1])
        response = self.vote(self.reviewers[0], "NO_AVALADO")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PresentacionAval.objects.count(), 2)

    def test_only_assigned_reviewers_can_vote(self):
        self.assertEqual(self.vote(self.author).status_code, 403)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post(self.vote_url, {}, format="json").status_code, 401)

    def test_requires_corrected_version_and_valid_payload(self):
        self.version.stage = VersionStage.INICIAL
        self.version.save()
        self.assertEqual(self.vote(self.reviewers[0]).status_code, 400)
        self.assertEqual(self.vote(self.reviewers[0], "ACEPTADO").status_code, 400)
        self.client.force_authenticate(self.reviewers[0])
        self.assertEqual(self.client.post(self.vote_url, {
            "article_id": self.article.pk, "decision": "AVALADO",
        }, format="json").status_code, 400)

    def test_votes_from_previous_correction_do_not_count(self):
        self.vote(self.reviewers[0])
        latest = ArticleVersion.objects.create(
            article=self.article, version_number=2,
            stage=VersionStage.CORREGIDA_PRESENTACION, pdf_url="articles/qa/v2.pdf",
        )
        response = self.vote(self.reviewers[1])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["version_id"], latest.pk)
        self.assertEqual(response.data["article_status"], ArticleStatus.ACEPTADO)
        self.assertEqual(self.vote(self.reviewers[0]).status_code, 201)

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_correction_creates_version_with_existing_storage(self, upload_pdf):
        response = self.upload()
        self.assertEqual(response.status_code, 201)
        version = self.article.versions.get(version_number=2)
        self.assertEqual(version.stage, VersionStage.CORREGIDA_PRESENTACION)
        upload_pdf.assert_called_once_with(
            f"articles/{self.article.pk}/v2-correction.pdf", b"%PDF-1.4\nQA",
        )

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_rejected_disabled_and_unaccepted_articles_reject_corrections(self, upload_pdf):
        for state in [ArticleStatus.RECHAZADO, ArticleStatus.DESHABILITADO, ArticleStatus.POSTULADO]:
            self.article.status = state
            self.article.save()
            self.assertEqual(self.upload().status_code, 400)
            self.assertEqual(self.vote(self.reviewers[0]).status_code, 400)
        self.article.status = ArticleStatus.ACEPTADO
        self.article.is_enabled = False
        self.article.save()
        self.assertEqual(self.upload().status_code, 400)
        upload_pdf.assert_not_called()

    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_correction_requires_owner_and_current_deadline(self, upload_pdf):
        self.assertEqual(self.upload(self.reviewers[0]).status_code, 403)
        self.conference.presentation_version_deadline -= timedelta(days=1)
        self.conference.save()
        self.assertEqual(self.upload().status_code, 400)
        self.conference.delete()
        self.assertEqual(self.upload().status_code, 400)
        upload_pdf.assert_not_called()

    @patch("apps.articles.correction_views.storage.delete_file")
    @patch("apps.articles.correction_views.storage.upload_pdf")
    def test_failed_version_creation_removes_uploaded_pdf(self, upload_pdf, delete_file):
        with patch("apps.articles.correction_views.ArticleVersion.objects.create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.upload()
        delete_file.assert_called_once_with(f"articles/{self.article.pk}/v2-correction.pdf")
        self.assertEqual(self.article.versions.count(), 1)

    def test_vote_and_status_are_rolled_back_together(self):
        self.vote(self.reviewers[0])
        with patch("apps.reviews.services.Article.save", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.vote(self.reviewers[1])
        self.assertEqual(PresentacionAval.objects.count(), 1)
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)


@skipUnless(connection.vendor == "postgresql", "Requiere bloqueos de fila de PostgreSQL")
class ConcurrentPresentationAvalTests(PresentationCaseMixin, TransactionTestCase):
    def simultaneous_votes(self, reviewers):
        barrier = Barrier(2)

        def send(reviewer):
            close_old_connections()
            try:
                client = APIClient()
                client.force_authenticate(reviewer)
                barrier.wait(timeout=10)
                return client.post(self.vote_url, {
                    "article_id": self.article.pk, "decision": "AVALADO",
                    "comments": "Correcciones verificadas por el jurado asignado.",
                }, format="json").status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(send, reviewers))

    def test_concurrent_favorable_votes_reach_consensus(self):
        self.assertEqual(self.simultaneous_votes(self.reviewers[:2]), [201, 201])
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.AVAL_PRESENTACION)
        self.assertEqual(PresentacionAval.objects.count(), 2)

    def test_concurrent_duplicate_vote_is_rejected(self):
        results = self.simultaneous_votes([self.reviewers[0], self.reviewers[0]])
        self.assertEqual(sorted(results), [201, 400])
        self.assertEqual(PresentacionAval.objects.count(), 1)


@skipUnless(connection.vendor == "postgresql", "Requiere PostgreSQL para el servidor de prueba")
class PresentationHttpTests(PresentationCaseMixin, LiveServerTestCase):
    host = "127.0.0.1"

    def test_http_with_jwt_real_pdf_storage_and_response_times(self):
        def auth(user):
            return {"Authorization": f"Bearer {AccessToken.for_user(user)}"}

        with TemporaryDirectory(prefix="hu14-pdfs-") as directory:
            with override_settings(ARTICLE_PDF_STORAGE_BACKEND="local", ARTICLE_PDF_ROOT=directory):
                headers = auth(self.author)
                start = perf_counter()
                response = requests.post(
                    self.live_server_url + self.correction_url,
                    headers=headers,
                    files={"pdf": ("correction.pdf", b"%PDF-1.4\nQA", "application/pdf")},
                    timeout=10,
                )
                correction_ms = (perf_counter() - start) * 1000
                self.assertEqual(response.status_code, 201, response.text)
                version = self.article.versions.get(pk=response.json()["id"])
                with storage.open_pdf(version.pdf_url) as pdf:
                    self.assertEqual(pdf.read(), b"%PDF-1.4\nQA")

                vote_times = []
                for reviewer in self.reviewers[:2]:
                    headers = auth(reviewer)
                    start = perf_counter()
                    response = requests.post(
                        self.live_server_url + self.vote_url,
                        headers=headers,
                        json={"article_id": self.article.pk, "decision": "AVALADO",
                              "comments": "La corrección cumple las observaciones técnicas."},
                        timeout=10,
                    )
                    vote_times.append((perf_counter() - start) * 1000)
                    self.assertEqual(response.status_code, 201, response.text)
                self.assertEqual(response.json()["article_status"], ArticleStatus.AVAL_PRESENTACION)
                print(f"HU14 HTTP local: corrección={correction_ms:.1f} ms; avales={vote_times}")
                self.assertLess(correction_ms, 400)
                self.assertLess(max(vote_times), 400)
