from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    Conference,
    Decision,
    Evaluation,
    PublicacionAval,
    ThematicLine,
    VersionStage,
)
from apps.users.models import CustomUser, Role, RoleName

from . import storage

BOGOTA = ZoneInfo("America/Bogota")


def _today():
    return timezone.now().astimezone(BOGOTA).date()


def _make_pdf(name="doc.pdf", body=b"contenido", content_type="application/pdf", header=b"%PDF-1.4\n"):
    return SimpleUploadedFile(name, header + body, content_type=content_type)


class ArticleFinalSubmissionTests(TestCase):
    def setUp(self):
        self.tmp_dir = TemporaryDirectory()
        self.addCleanup(self.tmp_dir.cleanup)
        self.storage_override = override_settings(
            ARTICLE_PDF_STORAGE_BACKEND="local",
            ARTICLE_PDF_ROOT=Path(self.tmp_dir.name),
        )
        self.storage_override.enable()
        self.addCleanup(self.storage_override.disable)

        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author = CustomUser.objects.create_user(
            email="autor.final@correounivalle.edu.co",
            password="Clave-Segura-123",
            full_name="Autor Principal",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.other_author = CustomUser.objects.create_user(
            email="ajeno.final@correounivalle.edu.co",
            password="Clave-Segura-123",
            full_name="Autor Ajeno",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.committee = CustomUser.objects.create_user(
            email="comite.final@correounivalle.edu.co",
            password="Clave-Segura-123",
            full_name="Comite Evaluador",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.multi_role = CustomUser.objects.create_user(
            email="multi.final@correounivalle.edu.co",
            password="Clave-Segura-123",
            full_name="Usuario Multirrol",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR, RoleName.COMITE],
        )
        self.unassigned_committee = CustomUser.objects.create_user(
            email="comite.noasignado@correounivalle.edu.co",
            password="Clave-Segura-123",
            full_name="Comite Sin Asignación",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )

        today = _today()
        self.conference = Conference.objects.create(
            edition_name="Symposia 2026",
            submission_deadline=today - timedelta(days=20),
            evaluation_deadline=today - timedelta(days=10),
            presentation_version_deadline=today - timedelta(days=2),
            publication_version_deadline=today + timedelta(days=10),
            event_start_date=today - timedelta(days=10),
            event_end_date=today - timedelta(days=2),
        )
        thematic_line = ThematicLine.objects.first() or ThematicLine.objects.create(
            name="Ingeniería de Software"
        )
        self.article = Article.objects.create(
            title="Artículo con aval de presentación",
            abstract="Resumen completo del artículo.",
            keywords="django, pdf, copyright",
            thematic_line=thematic_line,
            responsible_author=self.author,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        self.initial_version = ArticleVersion.objects.create(
            article=self.article,
            version_number=1,
            stage=VersionStage.INICIAL,
            pdf_url=f"articles/{self.article.id}/v1.pdf",
        )
        for reviewer in (self.committee, self.multi_role):
            assignment = ArticleReviewer.objects.create(
                article=self.article,
                reviewer=reviewer,
            )
            Evaluation.objects.create(
                version=self.initial_version,
                assignment=assignment,
                originality_score=4,
                technical_quality_score=4,
                relevance_score=4,
                comments="Evaluación inicial para la prueba de permisos.",
                decision=Decision.ACEPTADO,
            )
        self.url = f"/api/v1/articles/{self.article.id}/final-submission/"
        self.pdf_url = f"/api/v1/articles/{self.article.id}/pdf/"
        self.copyright_url = f"/api/v1/articles/{self.article.id}/copyright-pdf/"
        self.client = APIClient()

    def test_post_final_submission_succeeds_and_persists_both_pdfs(self):
        self.client.force_authenticate(user=self.author)
        final_bytes = b"%PDF-1.4\nfinal-camera-ready-bytes"
        copyright_bytes = b"%PDF-1.4\ncopyright-signed-bytes"

        response = self.client.post(
            self.url,
            {
                "final_pdf": SimpleUploadedFile("final.PDF", final_bytes, content_type="application/pdf"),
                "copyright_pdf": SimpleUploadedFile("cesion.pdf", copyright_bytes, content_type="application/pdf"),
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["article_id"], self.article.id)
        self.assertEqual(data["article_status"], ArticleStatus.AVAL_PRESENTACION)
        self.assertEqual(data["version"]["version_number"], 2)
        self.assertEqual(data["version"]["stage"], VersionStage.FINAL_PUBLICACION)
        self.assertTrue(data["version"]["has_final_pdf"])
        self.assertTrue(data["version"]["has_copyright_pdf"])
        self.assertIn("download_urls", data)

        version = ArticleVersion.objects.get(pk=data["version"]["id"])
        self.assertEqual(version.stage, VersionStage.FINAL_PUBLICACION)
        self.assertEqual(version.final_pdf, f"articles/{self.article.id}/v2-final.pdf")
        self.assertEqual(version.pdf_url, version.final_pdf)
        self.assertEqual(version.copyrightpdf, f"articles/{self.article.id}/v2-copyright.pdf")
        self.assertEqual((Path(self.tmp_dir.name) / version.final_pdf).read_bytes(), final_bytes)
        self.assertEqual((Path(self.tmp_dir.name) / version.copyrightpdf).read_bytes(), copyright_bytes)

    def test_post_rejects_missing_files(self):
        self.client.force_authenticate(user=self.author)

        resp_no_copyright = self.client.post(
            self.url, {"final_pdf": _make_pdf("final.pdf")}, format="multipart"
        )
        self.assertEqual(resp_no_copyright.status_code, 400)

        resp_no_final = self.client.post(
            self.url, {"copyright_pdf": _make_pdf("copyright.pdf")}, format="multipart"
        )
        self.assertEqual(resp_no_final.status_code, 400)

    def test_post_rejects_invalid_extension_magic_bytes_mime_and_oversize(self):
        self.client.force_authenticate(user=self.author)

        bad_ext = self.client.post(
            self.url,
            {"final_pdf": _make_pdf("final.txt"), "copyright_pdf": _make_pdf("copyright.pdf")},
            format="multipart",
        )
        self.assertEqual(bad_ext.status_code, 400)

        bad_magic = self.client.post(
            self.url,
            {
                "final_pdf": _make_pdf("final.pdf"),
                "copyright_pdf": _make_pdf("copyright.pdf", header=b"NOTPDF"),
            },
            format="multipart",
        )
        self.assertEqual(bad_magic.status_code, 400)

        bad_mime = self.client.post(
            self.url,
            {
                "final_pdf": _make_pdf("final.pdf", content_type="text/plain"),
                "copyright_pdf": _make_pdf("copyright.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(bad_mime.status_code, 400)

        oversize_body = b"0" * (10 * 1024 * 1024 + 1)
        too_big = self.client.post(
            self.url,
            {
                "final_pdf": _make_pdf("final.pdf", body=oversize_body),
                "copyright_pdf": _make_pdf("copyright.pdf"),
            },
            format="multipart",
        )
        self.assertEqual(too_big.status_code, 400)

    def test_post_rejects_expired_deadline_and_wrong_status(self):
        self.client.force_authenticate(user=self.author)

        self.conference.event_end_date = _today()
        self.conference.save(update_fields=["event_end_date"])
        resp_before_window = self.client.post(
            self.url,
            {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")},
            format="multipart",
        )
        self.assertEqual(resp_before_window.status_code, 400)

        self.conference.event_end_date = _today() - timedelta(days=2)
        self.conference.publication_version_deadline = _today() - timedelta(days=1)
        self.conference.save(update_fields=["event_end_date", "publication_version_deadline"])
        resp_expired = self.client.post(
            self.url,
            {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")},
            format="multipart",
        )
        self.assertEqual(resp_expired.status_code, 400)

        self.conference.publication_version_deadline = _today() + timedelta(days=5)
        self.conference.save(update_fields=["publication_version_deadline"])
        self.article.status = ArticleStatus.ACEPTADO
        self.article.save(update_fields=["status"])
        resp_wrong_status = self.client.post(
            self.url,
            {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")},
            format="multipart",
        )
        self.assertEqual(resp_wrong_status.status_code, 400)

    def test_post_rolls_back_storage_if_second_upload_or_db_fails(self):
        self.client.force_authenticate(user=self.author)
        real_upload = storage.upload_pdf
        calls = {"count": 0}

        def fail_second(path, content):
            calls["count"] += 1
            if calls["count"] == 2:
                raise RuntimeError("fallo subiendo copyright")
            return real_upload(path, content)

        with patch.object(storage, "upload_pdf", side_effect=fail_second):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    self.url,
                    {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")},
                    format="multipart",
                )

        self.assertEqual(
            ArticleVersion.objects.filter(article=self.article, stage=VersionStage.FINAL_PUBLICACION).count(),
            0,
        )
        self.assertEqual(list(Path(self.tmp_dir.name).rglob("*.pdf")), [])

        with patch.object(ArticleVersion.objects, "create", side_effect=RuntimeError("fallo bd")):
            with self.assertRaises(RuntimeError):
                self.client.post(
                    self.url,
                    {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")},
                    format="multipart",
                )

        self.assertEqual(list(Path(self.tmp_dir.name).rglob("*.pdf")), [])

    def test_post_permissions_anonymous_401_and_other_author_403(self):
        payload = {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")}
        self.assertEqual(self.client.post(self.url, payload, format="multipart").status_code, 401)

        self.client.force_authenticate(user=self.other_author)
        self.assertEqual(
            self.client.post(
                self.url,
                {"final_pdf": _make_pdf("final.pdf"), "copyright_pdf": _make_pdf("copyright.pdf")},
                format="multipart",
            ).status_code,
            403,
        )

    def test_get_final_submission_and_protected_downloads(self):
        final_bytes = b"%PDF-1.4\ncontenido-definitivo-exacto"
        copyright_bytes = b"%PDF-1.4\ncesion-de-derechos-exacta"
        self.client.force_authenticate(user=self.author)
        post_resp = self.client.post(
            self.url,
            {
                "final_pdf": SimpleUploadedFile("final.pdf", final_bytes, content_type="application/pdf"),
                "copyright_pdf": SimpleUploadedFile("copyright.pdf", copyright_bytes, content_type="application/pdf"),
            },
            format="multipart",
        )
        self.assertEqual(post_resp.status_code, 201)

        # GET final-submission
        get_owner = self.client.get(self.url)
        self.assertEqual(get_owner.status_code, 200)
        self.assertTrue(get_owner.json()["has_final_submission"])
        self.assertEqual(
            get_owner.json()["publication_available_from"],
            (_today() - timedelta(days=1)).isoformat(),
        )
        self.assertIsNone(get_owner.json()["publication_approval"])

        # Anónimo → 401
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.copyright_url).status_code, 401)
        self.assertEqual(self.client.get(self.url).status_code, 401)

        # Autor ajeno → 403
        self.client.force_authenticate(user=self.other_author)
        self.assertEqual(self.client.get(self.copyright_url).status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)

        # Dueño → 200 e integridad exacta de bytes
        self.client.force_authenticate(user=self.author)
        resp_copy = self.client.get(self.copyright_url)
        self.assertEqual(resp_copy.status_code, 200)
        self.assertEqual(resp_copy["Content-Type"], "application/pdf")
        self.assertEqual(b"".join(resp_copy.streaming_content), copyright_bytes)

        resp_pdf = self.client.get(self.pdf_url)
        self.assertEqual(resp_pdf.status_code, 200)
        self.assertEqual(resp_pdf["Content-Type"], "application/pdf")
        self.assertEqual(b"".join(resp_pdf.streaming_content), final_bytes)

        # Comité → 200
        self.client.force_authenticate(user=self.committee)
        resp_committee = self.client.get(self.copyright_url)
        self.assertEqual(resp_committee.status_code, 200)
        self.assertEqual(b"".join(resp_committee.streaming_content), copyright_bytes)

        self.client.force_authenticate(user=self.unassigned_committee)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(self.copyright_url).status_code, 403)

        # Multirrol con X-Active-Role: AUTOR (ajeno) → 403; con COMITE → 200
        self.client.force_authenticate(user=self.multi_role)
        self.assertEqual(
            self.client.get(self.copyright_url, HTTP_X_ACTIVE_ROLE=RoleName.AUTOR).status_code,
            403,
        )
        resp_multi_comite = self.client.get(
            self.copyright_url, HTTP_X_ACTIVE_ROLE=RoleName.COMITE
        )
        self.assertEqual(resp_multi_comite.status_code, 200)
        self.assertEqual(b"".join(resp_multi_comite.streaming_content), copyright_bytes)

        # GET final-submission refleja PublicacionAval cuando existe
        version = self.article.versions.get(stage=VersionStage.FINAL_PUBLICACION)
        PublicacionAval.objects.create(
            article=self.article,
            version=version,
            is_approved=True,
            approved_at=timezone.now(),
        )
        get_comite = self.client.get(self.url, HTTP_X_ACTIVE_ROLE=RoleName.COMITE)
        self.assertEqual(get_comite.status_code, 200)
        self.assertTrue(get_comite.json()["publication_approval"]["is_approved"])
        self.assertEqual(get_comite.json()["publication_approval"]["version_id"], version.id)
