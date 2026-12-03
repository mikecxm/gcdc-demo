from django.db import transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.conferences.models import (
    Article, ArticleStatus, ArticleVersion, Conference, VersionStage,
)

from . import storage
from .submission_views import BOGOTA, IsAuthor
from .version_views import ArticleVersionSerializer, PdfUploadSerializer


class ArticleCorrectionView(APIView):
    """Recibe la versión corregida para solicitar el aval de presentación."""

    permission_classes = [IsAuthor]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        serializer = PdfUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pdf = serializer.validated_data["pdf"]
        uploaded_path = None
        try:
            with transaction.atomic():
                article = get_object_or_404(Article.objects.select_for_update(), pk=pk)
                if article.responsible_author_id != request.user.id:
                    raise PermissionDenied("Solo el autor responsable puede enviar la corrección.")
                if not article.is_enabled or article.status != ArticleStatus.ACEPTADO:
                    raise ValidationError("El artículo debe estar habilitado y ACEPTADO.")

                conference = Conference.objects.order_by("-event_start_date").first()
                if conference is None:
                    raise ValidationError("No hay una conferencia configurada.")
                today = timezone.now().astimezone(BOGOTA).date()
                if today > conference.presentation_version_deadline:
                    raise ValidationError("El plazo de entrega de la versión corregida ya venció.")

                last = article.versions.aggregate(last=Max("version_number"))["last"]
                number = (last or 0) + 1
                path = f"articles/{article.id}/v{number}-correction.pdf"
                storage.upload_pdf(path, pdf.read())
                uploaded_path = path
                version = ArticleVersion.objects.create(
                    article=article,
                    version_number=number,
                    stage=VersionStage.CORREGIDA_PRESENTACION,
                    pdf_url=path,
                )
        except Exception:
            if uploaded_path:
                try:
                    storage.delete_file(uploaded_path)
                except Exception:
                    pass
            raise

        return Response(ArticleVersionSerializer(version).data, status=status.HTTP_201_CREATED)
