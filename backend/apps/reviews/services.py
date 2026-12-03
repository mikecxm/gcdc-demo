from django.contrib.auth import get_user_model
from django.db import models, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleMetadataAudit,
    ArticleVersion,
    CoAuthor,
    Decision,
    Evaluation,
    PublicacionAval,
    PresentacionAval,
    PresentationApprovalStatus,
    VersionStage,
)
from apps.users.models import RoleName

User = get_user_model()


def get_balanced_reviewer_suggestions(article, limit=6):
    """
    GCDC-161 (HU-12): Algoritmo de sugerencia balanceada de jurados.

    Retorna una lista de miembros del comité sugeridos como jurados para el artículo dado,
    ordenados por menor carga asignada (balanceo) y excluyendo:
    - El autor responsable del artículo.
    - Los coautores registrados del artículo (por email).
    - Jurados ya asignados al artículo.

    Args:
        article: Instancia de Article.
        limit: Máximo de sugerencias a retornar.

    Returns:
        QuerySet de usuarios con anotación `current_assignments`.
    """
    # IDs de personas con conflicto de interés
    coauthor_emails = list(
        CoAuthor.objects.filter(article=article).values_list("email", flat=True)
    )
    already_assigned_ids = list(
        ArticleReviewer.objects.filter(article=article).values_list(
            "reviewer_id", flat=True
        )
    )

    # Excluir: autor, coautores (por email), ya asignados
    excluded_ids = [article.responsible_author_id] + already_assigned_ids

    candidates = (
        User.objects.filter(
            is_active=True,
            deleted_at__isnull=True,
            user_roles__role__name=RoleName.COMITE,
        )
        .exclude(id__in=excluded_ids)
        .exclude(email__in=coauthor_emails)
        .annotate(
            current_assignments=models.Count("reviewer_assignments"),
            thematic_affinity=models.Count(
                "reviewer_assignments",
                filter=models.Q(
                    reviewer_assignments__article__thematic_line=article.thematic_line
                ),
            ),
        )
        .order_by("current_assignments", "-thematic_affinity", "full_name")[:limit]
    )

    return candidates


def validate_reviewer_conflicts(article, reviewer_ids):
    """
    GCDC-161 (HU-12): Valida que ninguno de los jurados propuestos tenga conflicto de interés.

    Conflictos:
    1. El jurado es el autor responsable del artículo.
    2. El jurado es un coautor del artículo (por email).
    3. El jurado ya fue asignado a este artículo.
    4. El jurado no tiene rol COMITE.

    Returns:
        Lista de errores (vacía si no hay conflictos).
    """
    errors = []

    # 1. Verificar que los usuarios existen y tienen rol COMITE
    reviewers = User.objects.filter(id__in=reviewer_ids, is_active=True)
    found_ids = set(reviewers.values_list("id", flat=True))
    missing_ids = set(reviewer_ids) - found_ids
    if missing_ids:
        errors.append(
            f"Los siguientes IDs de usuario no existen o están inactivos: {sorted(missing_ids)}"
        )
        return errors

    for reviewer in reviewers:
        if not reviewer.has_role(RoleName.COMITE):
            errors.append(
                f"El usuario {reviewer.email} (ID {reviewer.id}) no tiene rol COMITE."
            )

    # 2. Autor responsable no puede ser jurado de su propio artículo
    if article.responsible_author_id in reviewer_ids:
        errors.append(
            "Conflicto de interés: el autor responsable no puede ser jurado de su propio artículo."
        )

    # 3. Coautores no pueden ser jurados
    coauthor_emails = set(
        CoAuthor.objects.filter(article=article).values_list("email", flat=True)
    )
    for reviewer in reviewers:
        if reviewer.email in coauthor_emails:
            errors.append(
                f"Conflicto de interés: {reviewer.email} (ID {reviewer.id}) es coautor del artículo."
            )

    # 4. Jurados ya asignados
    already_assigned = set(
        ArticleReviewer.objects.filter(
            article=article, reviewer_id__in=reviewer_ids
        ).values_list("reviewer_id", flat=True)
    )
    if already_assigned:
        errors.append(
            f"Los siguientes jurados ya están asignados a este artículo: {sorted(already_assigned)}"
        )

    return errors


class ConsensusDecisionService:
    """
    GCDC-165 (HU-13): Servicio de dominio para registrar evaluaciones de jurados
    y aplicar la regla de consenso por mayoría simple (2 o más votos de 3).
    """

    @staticmethod
    def register_evaluation(
        *,
        user,
        version,
        originality_score,
        technical_quality_score,
        relevance_score,
        comments,
        decision,
    ):
        with transaction.atomic():
            article = (
                Article.objects.select_for_update()
                .only("id", "status", "is_enabled")
                .get(pk=version.article_id)
            )

            if not article.is_enabled:
                raise ValidationError(
                    {"detail": "El artículo está deshabilitado y no puede evaluarse."}
                )

            existing_counts = Evaluation.objects.filter(
                version_id=version.id
            ).aggregate(
                total=models.Count("id"),
                accepted=models.Count(
                    "id", filter=models.Q(decision=Decision.ACEPTADO)
                ),
                rejected=models.Count(
                    "id", filter=models.Q(decision=Decision.RECHAZADO)
                ),
            )
            has_final_consensus = (
                article.status == ArticleStatus.ACEPTADO
                and existing_counts["accepted"] >= 2
            ) or (
                article.status == ArticleStatus.RECHAZADO
                and existing_counts["rejected"] >= 2
            )

            if existing_counts["total"] >= 3:
                raise ValidationError(
                    {"detail": "Ya se completaron las tres evaluaciones del artículo."}
                )

            if (
                article.status != ArticleStatus.EN_REVISION
                and not has_final_consensus
            ):
                raise ValidationError(
                    {
                        "detail": (
                            "El artículo debe estar en estado EN_REVISION para recibir evaluaciones. "
                            f"Estado actual: {article.status}."
                        )
                    }
                )

            assignment = ArticleReviewer.objects.only(
                "id", "article_id", "reviewer_id"
            ).get(article_id=article.id, reviewer_id=user.id)

            if Evaluation.objects.filter(
                version_id=version.id, assignment_id=assignment.id
            ).exists():
                raise ValidationError(
                    {"detail": "Ya registraste una evaluación para esta versión del artículo."}
                )

            evaluation = Evaluation.objects.create(
                version=version,
                assignment=assignment,
                originality_score=originality_score,
                technical_quality_score=technical_quality_score,
                relevance_score=relevance_score,
                comments=comments,
                decision=decision,
            )

            counts = Evaluation.objects.filter(version_id=version.id).aggregate(
                total=models.Count("id"),
                accepted=models.Count(
                    "id", filter=models.Q(decision=Decision.ACEPTADO)
                ),
                rejected=models.Count(
                    "id", filter=models.Q(decision=Decision.RECHAZADO)
                ),
            )

            total = counts["total"]
            previous_status = article.status
            if total == 3 and counts["accepted"] >= 2:
                article.status = ArticleStatus.ACEPTADO
            elif total == 3 and counts["rejected"] >= 2:
                article.status = ArticleStatus.RECHAZADO

            if article.status != previous_status:
                article.save(update_fields=["status"])
                ArticleMetadataAudit.objects.create(
                    article=article,
                    field_name="status",
                    old_value=previous_status,
                    new_value=article.status,
                )

            return evaluation, article.status, total


class PresentationAvalService:
    """Registra el voto y concede el aval cuando hay dos votos favorables."""

    @staticmethod
    def record_approval(*, user, article_id, decision, comments):
        with transaction.atomic():
            try:
                # Los votos y las subidas de correcciones bloquean la misma fila.
                article = Article.objects.select_for_update().get(pk=article_id)
            except Article.DoesNotExist:
                raise NotFound("Artículo no encontrado.")

            if not article.is_enabled or article.status not in (
                ArticleStatus.ACEPTADO, ArticleStatus.AVAL_PRESENTACION,
            ):
                raise ValidationError("El artículo no admite avales de presentación.")

            assignment = ArticleReviewer.objects.filter(
                article=article, reviewer=user,
            ).first()
            if assignment is None or article.responsible_author_id == user.id:
                raise PermissionDenied("Solo un jurado asignado puede registrar este aval.")

            version = article.versions.filter(
                stage=VersionStage.CORREGIDA_PRESENTACION,
            ).order_by("-version_number").first()
            if version is None:
                raise ValidationError("Debe existir una versión corregida para presentación.")

            approval = PresentacionAval.objects.filter(
                version=version, assignment=assignment,
            ).first()
            if approval and approval.status != PresentationApprovalStatus.PENDIENTE:
                raise ValidationError("Ya registraste un voto para esta versión corregida.")
            if article.reviewer_assignments.count() != 3:
                raise ValidationError("El artículo debe tener tres jurados asignados.")

            if approval is None:
                approval = PresentacionAval(
                    article=article, version=version, assignment=assignment,
                )
            approval.status = decision
            approval.comments = comments
            approval.recorded_at = timezone.now()
            approval.save()

            favorable_votes = PresentacionAval.objects.filter(
                version=version, status=PresentationApprovalStatus.AVALADO,
            ).count()
            if favorable_votes >= 2 and article.status == ArticleStatus.ACEPTADO:
                article.status = ArticleStatus.AVAL_PRESENTACION
                article.save(update_fields=["status"])

            return approval, article.status


class PublicationAvalService:
    """GCDC-173 (HU-15): Registro transaccional del aval de publicación."""

    @staticmethod
    def record_approval(*, user, article_id, is_approved=True):
        with transaction.atomic():
            try:
                article = Article.objects.select_for_update().get(
                    pk=article_id, is_enabled=True
                )
            except Article.DoesNotExist:
                raise NotFound("Artículo no encontrado o deshabilitado.")

            is_coauthor = bool(
                user.email
                and CoAuthor.objects.filter(
                    article=article, email__iexact=user.email
                ).exists()
            )
            if article.responsible_author_id == user.id or is_coauthor:
                raise PermissionDenied(
                    "No puedes registrar aval de publicación en un artículo donde eres autor o coautor (conflicto de interés)."
                )

            if article.status == ArticleStatus.AVAL_PUBLICACION:
                raise ValidationError(
                    {"detail": "El artículo ya cuenta con aval para publicación."}
                )

            if article.status != ArticleStatus.AVAL_PRESENTACION:
                raise ValidationError(
                    {
                        "detail": (
                            "El artículo debe estar en estado Con aval para presentación. "
                            f"Estado actual: {article.status}."
                        )
                    }
                )

            final_version = (
                ArticleVersion.objects.filter(
                    article=article, stage=VersionStage.FINAL_PUBLICACION
                )
                .order_by("-version_number")
                .first()
            )
            has_both_pdfs = bool(
                final_version
                and (final_version.final_pdf or final_version.pdf_url)
                and final_version.copyrightpdf
            )
            if not has_both_pdfs:
                raise ValidationError(
                    {
                        "detail": (
                            "Debe existir una versión final y el documento de cesión de copyright cargados."
                        )
                    }
                )

            approval, created = PublicacionAval.objects.update_or_create(
                article=article,
                defaults={
                    "version": final_version,
                    "is_approved": is_approved,
                    "approved_at": timezone.now() if is_approved else None,
                },
            )

            if is_approved:
                article.status = ArticleStatus.AVAL_PUBLICACION
                article.save(update_fields=["status"])

            return approval, created, article.status
