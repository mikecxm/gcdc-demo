from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    CoAuthor,
    Decision,
    Evaluation,
    PublicacionAval,
    ThematicLine,
    VersionStage,
)
from apps.users.models import Role, RoleName

User = get_user_model()


class PublicationAvalEndpointTests(APITestCase):
    """Pruebas de GCDC-173 (HU-15): POST /api/v1/reviews/publication-aval/."""

    def setUp(self):
        for role_name in RoleName.values:
            Role.objects.get_or_create(name=role_name)

        self.author = User.objects.create_user(
            email="autor.pub@univalle.edu.co",
            password="Password123!",
            full_name="Autor Publicación",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR],
        )
        self.committee = User.objects.create_user(
            email="comite.pub@univalle.edu.co",
            password="Password123!",
            full_name="Miembro Comité",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.author_committee = User.objects.create_user(
            email="autor.comite.pub@univalle.edu.co",
            password="Password123!",
            full_name="Autor y Comité",
            affiliation="Universidad del Valle",
            roles=[RoleName.AUTOR, RoleName.COMITE],
        )
        self.coauthor_committee = User.objects.create_user(
            email="coautor.comite@univalle.edu.co",
            password="Password123!",
            full_name="Coautor Comité",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        self.unassigned_committee = User.objects.create_user(
            email="comite.sinrevision@univalle.edu.co",
            password="Password123!",
            full_name="Miembro sin evaluación",
            affiliation="Universidad del Valle",
            roles=[RoleName.COMITE],
        )
        thematic_line = ThematicLine.objects.first() or ThematicLine.objects.create(
            name="Sistemas Distribuidos"
        )
        self.article = Article.objects.create(
            title="Artículo listo para publicación",
            abstract="Resumen.",
            keywords="publicación, aval",
            thematic_line=thematic_line,
            responsible_author=self.author,
            status=ArticleStatus.AVAL_PRESENTACION,
        )
        CoAuthor.objects.create(
            article=self.article,
            full_name="Coautor Comité",
            email=self.coauthor_committee.email,
            affiliation="Universidad del Valle",
        )
        initial_version = ArticleVersion.objects.create(
            article=self.article,
            version_number=1,
            stage=VersionStage.INICIAL,
            pdf_url=f"articles/{self.article.id}/v1.pdf",
        )
        assignment = ArticleReviewer.objects.create(
            article=self.article,
            reviewer=self.committee,
        )
        Evaluation.objects.create(
            version=initial_version,
            assignment=assignment,
            originality_score=4,
            technical_quality_score=4,
            relevance_score=4,
            comments="Evaluación original del artículo para la prueba.",
            decision=Decision.ACEPTADO,
        )
        self.final_version = ArticleVersion.objects.create(
            article=self.article,
            version_number=2,
            stage=VersionStage.FINAL_PUBLICACION,
            pdf_url=f"articles/{self.article.id}/v2-final.pdf",
            final_pdf=f"articles/{self.article.id}/v2-final.pdf",
            copyrightpdf=f"articles/{self.article.id}/v2-copyright.pdf",
        )
        self.url = "/api/v1/reviews/publication-aval/"

    def test_committee_member_who_did_not_evaluate_cannot_grant_approval(self):
        self.client.force_authenticate(user=self.unassigned_committee)
        response = self.client.post(
            self.url, {"article_id": self.article.id, "is_approved": True}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(PublicacionAval.objects.filter(article=self.article).exists())

    def test_committee_approval_transitions_article_to_aval_publicacion(self):
        self.client.force_authenticate(user=self.committee)
        response = self.client.post(
            self.url, {"article_id": self.article.id, "is_approved": True}, format="json"
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        data = response.json()
        self.assertEqual(data["article_id"], self.article.id)
        self.assertEqual(data["version_id"], self.final_version.id)
        self.assertTrue(data["is_approved"])
        self.assertIsNotNone(data["approved_at"])
        self.assertEqual(data["article_status"], ArticleStatus.AVAL_PUBLICACION)

        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.AVAL_PUBLICACION)
        self.assertTrue(PublicacionAval.objects.filter(article=self.article, is_approved=True).exists())

    def test_committee_rejection_keeps_aval_presentacion_and_allows_later_approval(self):
        self.client.force_authenticate(user=self.committee)
        resp_reject = self.client.post(
            self.url, {"article_id": self.article.id, "is_approved": False}, format="json"
        )
        self.assertEqual(resp_reject.status_code, status.HTTP_201_CREATED)
        self.assertFalse(resp_reject.json()["is_approved"])
        self.assertIsNone(resp_reject.json()["approved_at"])
        self.assertEqual(resp_reject.json()["article_status"], ArticleStatus.AVAL_PRESENTACION)

        self.article.refresh_from_db()
        self.assertEqual(self.article.status, ArticleStatus.AVAL_PRESENTACION)

        resp_approve = self.client.post(
            self.url, {"article_id": self.article.id, "is_approved": True}, format="json"
        )
        self.assertEqual(resp_approve.status_code, status.HTTP_200_OK)
        self.assertTrue(resp_approve.json()["is_approved"])
        self.assertEqual(resp_approve.json()["article_status"], ArticleStatus.AVAL_PUBLICACION)

    def test_fails_400_when_missing_final_or_copyright_or_already_published_or_wrong_status(self):
        self.client.force_authenticate(user=self.committee)

        # Sin copyrightpdf
        self.final_version.copyrightpdf = ""
        self.final_version.save(update_fields=["copyrightpdf"])
        resp_no_copy = self.client.post(self.url, {"article_id": self.article.id}, format="json")
        self.assertEqual(resp_no_copy.status_code, status.HTTP_400_BAD_REQUEST)

        # Restaura copyright y prueba estado distinto a AVAL_PRESENTACION
        self.final_version.copyrightpdf = f"articles/{self.article.id}/v2-copyright.pdf"
        self.final_version.save(update_fields=["copyrightpdf"])
        self.article.status = ArticleStatus.ACEPTADO
        self.article.save(update_fields=["status"])
        resp_not_ready = self.client.post(self.url, {"article_id": self.article.id}, format="json")
        self.assertEqual(resp_not_ready.status_code, status.HTTP_400_BAD_REQUEST)

        # Ya tiene AVAL_PUBLICACION
        self.article.status = ArticleStatus.AVAL_PUBLICACION
        self.article.save(update_fields=["status"])
        resp_already = self.client.post(self.url, {"article_id": self.article.id}, format="json")
        self.assertEqual(resp_already.status_code, status.HTTP_400_BAD_REQUEST)

    def test_blocks_anonymous_author_active_role_autor_and_conflict_of_interest(self):
        # Anónimo → 401
        self.assertEqual(
            self.client.post(self.url, {"article_id": self.article.id}, format="json").status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        # Solo AUTOR → 403
        self.client.force_authenticate(user=self.author)
        self.assertEqual(
            self.client.post(self.url, {"article_id": self.article.id}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # COMITE actuando con X-Active-Role: AUTOR → 403
        self.client.force_authenticate(user=self.committee)
        self.assertEqual(
            self.client.post(
                self.url,
                {"article_id": self.article.id},
                format="json",
                HTTP_X_ACTIVE_ROLE=RoleName.AUTOR,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # COMITE que es coautor → 403
        self.client.force_authenticate(user=self.coauthor_committee)
        self.assertEqual(
            self.client.post(self.url, {"article_id": self.article.id}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # COMITE que es autor responsable → 403
        self.article.responsible_author = self.author_committee
        self.article.save(update_fields=["responsible_author"])
        self.client.force_authenticate(user=self.author_committee)
        self.assertEqual(
            self.client.post(self.url, {"article_id": self.article.id}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
