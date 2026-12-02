from rest_framework.permissions import BasePermission

from apps.conferences.models import ArticleReviewer, ArticleVersion


class IsAssignedReviewer(BasePermission):
    """
    GCDC-165 (HU-13): Verifica que el usuario autenticado por JWT sea uno de los
    jurados oficialmente asignados al artículo/versión enviada.

    Si no se puede resolver un article_id válido, delega la validación al
    serializador para que retorne HTTP 400 en lugar de 403. Tampoco bloquea
    votos duplicados aquí para que retornen HTTP 400 Bad Request.
    """

    message = "No eres jurado asignado a este artículo."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False

        version_id = request.data.get("version_id")
        article_id = request.data.get("article_id")

        if version_id is not None:
            resolved_article_id = (
                ArticleVersion.objects.filter(pk=version_id)
                .values_list("article_id", flat=True)
                .first()
            )
            if resolved_article_id is None:
                return True
            article_id = resolved_article_id

        if article_id is None:
            return True

        return ArticleReviewer.objects.filter(
            article_id=article_id,
            reviewer_id=request.user.id,
        ).exists()
