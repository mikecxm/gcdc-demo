from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied
from rest_framework.views import APIView

from apps.conferences.models import Article, VersionStage
from . import storage
from .permissions import (
    IsArticleOwnerOrCommitteeOrAdmin,
    IsArticleOwnerOrEvaluatingCommitteeMember,
)


def _select_version(queryset, raw_version_number):
    if raw_version_number is None:
        return queryset.order_by("-version_number").first()
    try:
        version_number = int(raw_version_number)
    except ValueError as error:
        raise Http404("La versión solicitada no existe.") from error
    return queryset.filter(version_number=version_number).first()


class ArticlePdfDownloadView(APIView):
    """Descarga la última versión o una versión indicada por número."""

    permission_classes = [IsArticleOwnerOrCommitteeOrAdmin]

    def get(self, request, pk):
        article = get_object_or_404(Article, pk=pk, is_enabled=True)
        self.check_object_permissions(request, article)
        version = _select_version(
            article.versions.all(), request.query_params.get("version_number")
        )
        if version is None:
            raise Http404("El articulo no tiene PDF.")
        if (
            version.stage == VersionStage.FINAL_PUBLICACION
            and not IsArticleOwnerOrEvaluatingCommitteeMember().has_object_permission(
                request, self, article
            )
        ):
            raise PermissionDenied(
                "Solo el autor responsable o un jurado que evaluó el artículo puede consultar la entrega final."
            )
        pdf_path = (
            version.final_pdf or version.pdf_url
            if version.stage == VersionStage.FINAL_PUBLICACION
            else version.pdf_url
        )
        try:
            pdf = storage.open_pdf(pdf_path)
        except FileNotFoundError:
            raise Http404("El PDF no esta disponible.")
        return FileResponse(
            pdf,
            as_attachment=True,
            filename=f"article-{article.pk}-v{version.version_number}.pdf",
            content_type="application/pdf",
        )


class ArticleCopyrightPdfDownloadView(APIView):
    """Descarga protegida del PDF de cesión de copyright (HU-15, GCDC-173/175)."""

    permission_classes = [IsArticleOwnerOrEvaluatingCommitteeMember]

    def get(self, request, pk):
        article = get_object_or_404(Article, pk=pk, is_enabled=True)
        self.check_object_permissions(request, article)
        version = _select_version(
            article.versions.filter(stage=VersionStage.FINAL_PUBLICACION),
            request.query_params.get("version_number"),
        )
        if version is None or not version.copyrightpdf:
            raise Http404("El artículo no tiene documento de cesión de copyright.")
        try:
            pdf = storage.open_pdf(version.copyrightpdf)
        except FileNotFoundError:
            raise Http404("El documento de cesión de copyright no está disponible.")
        return FileResponse(
            pdf,
            as_attachment=True,
            filename=f"article-{article.pk}-v{version.version_number}-copyright.pdf",
            content_type="application/pdf",
        )
