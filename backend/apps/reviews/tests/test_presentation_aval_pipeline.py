from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.articles import storage
from apps.articles.submission_views import BOGOTA
from apps.conferences.models import (
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    PresentationApprovalStatus,
    PresentacionAval,
    VersionStage,
)
from apps.reviews.tests.factories import UserFactory
from apps.reviews.tests.test_presentation_aval import PresentationCaseMixin
from apps.users.models import RoleName


class PresentationAvalPipelineTests(PresentationCaseMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.pdf_directory = TemporaryDirectory(prefix="hu14-pipeline-")
        self.addCleanup(self.pdf_directory.cleanup)
        storage_settings = override_settings(
            ARTICLE_PDF_STORAGE_BACKEND="local",
            ARTICLE_PDF_ROOT=self.pdf_directory.name,
        )
        storage_settings.enable()
        self.addCleanup(storage_settings.disable)

    def valid_pdf(self):
        return b"%PDF-1.4\nHU-14 pipeline QA\n%%EOF\n"

    def submit_correction(self):
        self.client.force_authenticate(self.author)
        return self.client.post(
            self.correction_url,
            {
                "pdf": SimpleUploadedFile(
                    "correction.pdf", self.valid_pdf(), "application/pdf",
                ),
            },
            format="multipart",
        )

    def submit_vote(self, reviewer, decision):
        self.client.force_authenticate(reviewer)
        return self.client.post(
            self.vote_url,
            {
                "article_id": self.article.pk,
                "decision": decision,
                "comments": "La corrección fue revisada por el jurado.",
            },
            format="json",
        )

    def test_correction_within_deadline_persists_corrected_version(self):
        response = self.submit_correction()

        self.assertEqual(response.status_code, 201, response.data)
        corrected_version = ArticleVersion.objects.get(
            article=self.article, version_number=2,
        )
        self.assertEqual(response.data["id"], corrected_version.pk)
        self.assertEqual(
            corrected_version.stage, VersionStage.CORREGIDA_PRESENTACION,
        )
        self.assertEqual(self.article.versions.count(), 2)
        with storage.open_pdf(corrected_version.pdf_url) as stored_pdf:
            self.assertEqual(stored_pdf.read(), self.valid_pdf())

    def test_correction_after_deadline_is_rejected_without_new_version(self):
        today = timezone.now().astimezone(BOGOTA).date()
        self.conference.presentation_version_deadline = today - timedelta(days=1)
        self.conference.save(update_fields=["presentation_version_deadline"])

        response = self.submit_correction()

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.article.versions.count(), 1)
        self.assertEqual(
            list(Path(self.pdf_directory.name).rglob("*")), [],
        )

    def test_two_favorable_votes_persist_and_grant_presentation_aval(self):
        first_reviewer, second_reviewer = self.reviewers[:2]
        first_response = self.submit_vote(first_reviewer, "AVALADO")

        self.assertEqual(first_response.status_code, 201, first_response.data)
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)
        first_approval = PresentacionAval.objects.get(
            article=self.article,
            version=self.version,
            assignment__reviewer=first_reviewer,
        )
        self.assertEqual(
            first_approval.status, PresentationApprovalStatus.AVALADO,
        )

        self.client.force_authenticate(second_reviewer)
        second_payload = {
            "article_id": self.article.pk,
            "decision": "AVALADO",
            "comments": "La corrección fue revisada por el jurado.",
        }
        started = perf_counter()
        second_response = self.client.post(
            self.vote_url, second_payload, format="json",
        )
        transition_elapsed_ms = (perf_counter() - started) * 1000

        self.assertLess(
            transition_elapsed_ms,
            400,
            f"La petición que completa el consenso tardó "
            f"{transition_elapsed_ms:.2f} ms.",
        )
        self.assertEqual(second_response.status_code, 201, second_response.data)
        self.assertEqual(
            second_response.data["article_status"],
            ArticleStatus.AVAL_PRESENTACION,
        )
        second_approval = PresentacionAval.objects.get(
            article=self.article,
            version=self.version,
            assignment__reviewer=second_reviewer,
        )
        self.assertEqual(
            second_approval.status, PresentationApprovalStatus.AVALADO,
        )
        self.assertEqual(
            PresentacionAval.objects.filter(
                article=self.article, version=self.version,
            ).count(),
            2,
        )
        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.AVAL_PRESENTACION)

    def test_two_negative_votes_persist_without_presentation_aval(self):
        for reviewer in self.reviewers[:2]:
            response = self.submit_vote(reviewer, "NO_AVALADO")
            self.assertEqual(response.status_code, 201, response.data)

        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)
        self.assertEqual(
            set(
                PresentacionAval.objects.filter(
                    article=self.article, version=self.version,
                ).values_list("assignment__reviewer_id", "status")
            ),
            {
                (self.reviewers[0].pk, PresentationApprovalStatus.NO_AVALADO),
                (self.reviewers[1].pk, PresentationApprovalStatus.NO_AVALADO),
            },
        )

    def test_author_and_unassigned_committee_cannot_vote(self):
        self.assertTrue(self.author.has_role(RoleName.AUTOR))
        unassigned_committee = UserFactory(committee=True)
        self.assertTrue(unassigned_committee.has_role(RoleName.COMITE))
        self.assertFalse(
            ArticleReviewer.objects.filter(
                article=self.article, reviewer=unassigned_committee,
            ).exists()
        )

        for user in (self.author, unassigned_committee):
            with self.subTest(user_role="AUTOR" if user == self.author else "COMITE"):
                response = self.submit_vote(user, "AVALADO")

                self.assertEqual(response.status_code, 403, response.data)
                self.assertFalse(
                    PresentacionAval.objects.filter(
                        article=self.article,
                    ).exists()
                )
                self.article.refresh_from_db()
                self.assertEqual(self.article.status, ArticleStatus.ACEPTADO)
