from datetime import timedelta

from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.conferences.models import (
    Article,
    ArticleStatus,
    ArticleVersion,
    Conference,
    PublicacionAval,
    VersionStage,
)

from . import storage
from .permissions import IsArticleOwnerOrEvaluatingCommitteeMember
from .submission_serializers import MAX_PDF_SIZE
from .submission_views import BOGOTA, IsAuthor


def validate_pdf_file(value):
    if value.size > MAX_PDF_SIZE:
        raise serializers.ValidationError("El PDF no puede superar 10 MB.")
    filename = (getattr(value, "name", "") or "").lower()
    if not filename.endswith(".pdf"):
        raise serializers.ValidationError("El archivo debe tener extensión .pdf.")
    if value.content_type != "application/pdf":
        raise serializers.ValidationError("El archivo debe ser application/pdf.")
    header = value.read(5)
    value.seek(0)
    if header != b"%PDF-":
        raise serializers.ValidationError("El archivo no es un PDF válido.")
    return value


class FinalSubmissionSerializer(serializers.Serializer):
    """Valida la entrega final dual (PDF definitivo + PDF de cesión de copyright)."""

    final_pdf = serializers.FileField()
    copyright_pdf = serializers.FileField()

    def validate_final_pdf(self, value):
        return validate_pdf_file(value)

    def validate_copyright_pdf(self, value):
        return validate_pdf_file(value)


def _serialize_final_version(version):
    return {
        "id": version.id,
        "version_number": version.version_number,
        "stage": version.stage,
        "uploaded_at": version.uploaded_at,
        "has_final_pdf": bool(version.final_pdf or version.pdf_url),
        "has_copyright_pdf": bool(version.copyrightpdf),
    }


def _download_urls(article_id, version_number):
    return {
        "final_pdf": f"/api/v1/articles/{article_id}/pdf/?version_number={version_number}",
        "copyright_pdf": f"/api/v1/articles/{article_id}/copyright-pdf/?version_number={version_number}",
    }


class ArticleFinalSubmissionView(APIView):
    """GET y POST /api/v1/articles/<pk>/final-submission/ (HU-15, GCDC-173)."""

    parser_classes = [MultiPartParser, FormParser]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthor()]
        return [IsArticleOwnerOrEvaluatingCommitteeMember()]

    def get(self, request, pk):
        article = get_object_or_404(Article, pk=pk, is_enabled=True)
        self.check_object_permissions(request, article)

        conference = Conference.objects.order_by("-event_start_date").first()
        final_version = (
            article.versions.filter(stage=VersionStage.FINAL_PUBLICACION)
            .order_by("-version_number")
            .first()
        )
        approval = PublicacionAval.objects.filter(article=article).first()

        return Response(
            {
                "article_id": article.id,
                "article_status": article.status,
                "publication_version_deadline": (
                    conference.publication_version_deadline.isoformat()
                    if conference and conference.publication_version_deadline
                    else None
                ),
                "publication_available_from": (
                    (conference.event_end_date + timedelta(days=1)).isoformat()
                    if conference and conference.event_end_date
                    else None
                ),
                "has_final_submission": bool(
                    final_version
                    and (final_version.final_pdf or final_version.pdf_url)
                    and final_version.copyrightpdf
                ),
                "version": _serialize_final_version(final_version) if final_version else None,
                "download_urls": (
                    _download_urls(article.id, final_version.version_number)
                    if final_version
                    else None
                ),
                "publication_approval": (
                    {
                        "is_approved": approval.is_approved,
                        "approved_at": approval.approved_at,
                        "version_id": approval.version_id,
                    }
                    if approval
                    else None
                ),
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, pk):
        payload = request.data
        article = get_object_or_404(Article, pk=pk)
        if article.responsible_author_id != request.user.id:
            return Response(
                {"detail": "Solo el autor responsable puede subir la versión final y cesión de copyright."},
                status=status.HTTP_403_FORBIDDEN,
            )

        conference = Conference.objects.order_by("-event_start_date").first()
        if conference is None:
            return Response(
                {"detail": "No hay una conferencia configurada para la entrega final."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        today = timezone.now().astimezone(BOGOTA).date()
        publication_available_from = conference.event_end_date + timedelta(days=1)
        if today < publication_available_from:
            return Response(
                {
                    "detail": (
                        "La entrega final se habilita el día siguiente a la finalización "
                        "de la conferencia."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if today > conference.publication_version_deadline:
            return Response(
                {"detail": "El plazo de entrega de la versión final y cesión de copyright ya venció."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = FinalSubmissionSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        final_pdf = serializer.validated_data["final_pdf"]
        copyright_pdf = serializer.validated_data["copyright_pdf"]

        uploaded_paths = []
        try:
            with transaction.atomic():
                article = Article.objects.select_for_update().get(pk=pk)
                if not article.is_enabled or article.status != ArticleStatus.AVAL_PRESENTACION:
                    return Response(
                        {
                            "detail": (
                                "El artículo debe estar habilitado y contar con aval de presentación vigente "
                                "para recibir la entrega final."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                last = ArticleVersion.objects.filter(article=article).aggregate(
                    Max("version_number")
                )["version_number__max"]
                next_version = (last or 0) + 1

                final_path = f"articles/{article.id}/v{next_version}-final.pdf"
                copyright_path = f"articles/{article.id}/v{next_version}-copyright.pdf"

                storage.upload_pdf(final_path, final_pdf.read())
                uploaded_paths.append(final_path)

                storage.upload_pdf(copyright_path, copyright_pdf.read())
                uploaded_paths.append(copyright_path)

                version = ArticleVersion.objects.create(
                    article=article,
                    version_number=next_version,
                    stage=VersionStage.FINAL_PUBLICACION,
                    pdf_url=final_path,
                    final_pdf=final_path,
                    copyrightpdf=copyright_path,
                )
        except Exception:
            for path in uploaded_paths:
                try:
                    storage.delete_file(path)
                except Exception:
                    pass
            raise

        return Response(
            {
                "article_id": article.id,
                "article_status": article.status,
                "version": _serialize_final_version(version),
                "download_urls": _download_urls(article.id, version.version_number),
            },
            status=status.HTTP_201_CREATED,
        )
