from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.conferences.models import (
    Article,
    ArticleReviewer,
    ArticleStatus,
    ArticleVersion,
    Conference,
    Evaluation,
    PresentacionAval,
    PresentationApprovalStatus,
    VersionStage,
)
from apps.users.models import RoleName
from apps.users.permissions import IsAdminOrCommittee

from .permissions import IsAssignedReviewer
from .serializers import (
    EvaluationCreateSerializer,
    EvaluationOutputSerializer,
    PublicationAvalSerializer,
    PresentationAvalSerializer,
    ReviewerAssignmentInputSerializer,
    ReviewerAssignmentOutputSerializer,
    ReviewerSuggestionSerializer,
)
from .services import (
    ConsensusDecisionService,
    PublicationAvalService,
    PresentationAvalService,
    get_balanced_reviewer_suggestions,
    validate_reviewer_conflicts,
)


BOGOTA = ZoneInfo("America/Bogota")

AUTHOR_ASSIGNMENT_CONFLICT = (
    "No puedes asignar jurados a un artículo del que eres autor responsable (conflicto de interés)."
)


def _serialize_article_version(version):
    if version is None:
        return None
    return {
        "id": version.id,
        "version_number": version.version_number,
        "stage": version.stage,
        "uploaded_at": version.uploaded_at,
    }


def _presentation_aval_counts(article_id, corrected_version):
    total_reviewers = ArticleReviewer.objects.filter(article_id=article_id).count()
    if corrected_version is None:
        return total_reviewers, 0, 0, total_reviewers
    approvals_qs = PresentacionAval.objects.filter(version_id=corrected_version.id)
    approved_count = approvals_qs.filter(
        status=PresentationApprovalStatus.AVALADO
    ).count()
    rejected_count = approvals_qs.filter(
        status=PresentationApprovalStatus.NO_AVALADO
    ).count()
    pending_count = max(total_reviewers - approved_count - rejected_count, 0)
    return total_reviewers, approved_count, rejected_count, pending_count


class AssignReviewersView(APIView):
    """Assign exactly three eligible committee members to a submitted article."""

    permission_classes = [IsAuthenticated, IsAdminOrCommittee]

    def post(self, request):
        serializer = ReviewerAssignmentInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        article_id = serializer.validated_data["article_id"]
        reviewer_ids = serializer.validated_data["reviewer_ids"]

        with transaction.atomic():
            # Serialize concurrent requests for the same article. Without this lock,
            # two requests can both see zero assignments and create six reviewers.
            try:
                article = Article.objects.select_for_update().get(
                    pk=article_id, is_enabled=True
                )
            except Article.DoesNotExist:
                return Response(
                    {"detail": "Artículo no encontrado o deshabilitado."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if article.responsible_author_id == request.user.id:
                return Response(
                    {"detail": AUTHOR_ASSIGNMENT_CONFLICT},
                    status=status.HTTP_403_FORBIDDEN,
                )

            if article.status != ArticleStatus.POSTULADO:
                return Response(
                    {
                        "detail": (
                            "El artículo debe estar en estado POSTULADO para asignar jurados. "
                            f"Estado actual: {article.status}."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            existing_count = ArticleReviewer.objects.filter(article=article).count()
            if existing_count:
                return Response(
                    {
                        "detail": (
                            f"Este artículo ya tiene {existing_count} jurados asignados."
                            if existing_count > 1
                            else f"Este artículo ya tiene {existing_count} jurado asignado."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            conflict_errors = validate_reviewer_conflicts(article, reviewer_ids)
            if conflict_errors:
                return Response(
                    {"detail": conflict_errors},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            assignments = [
                ArticleReviewer.objects.create(article=article, reviewer_id=reviewer_id)
                for reviewer_id in reviewer_ids
            ]
            article.status = ArticleStatus.EN_REVISION
            article.save(update_fields=["status"])

        output_serializer = ReviewerAssignmentOutputSerializer(assignments, many=True)
        return Response(
            {
                "article_id": article.id,
                "article_title": article.title,
                "article_status": article.status,
                "assignments": output_serializer.data,
            },
            status=status.HTTP_200_OK,
        )


class SuggestReviewersView(APIView):
    """Suggest committee members balanced by assignment count, excluding conflicts."""

    permission_classes = [IsAuthenticated, IsAdminOrCommittee]

    def get(self, request):
        article_id = request.query_params.get("article_id")
        if not article_id:
            return Response(
                {"detail": "Se requiere el parámetro article_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            article = Article.objects.get(pk=article_id, is_enabled=True)
        except (Article.DoesNotExist, ValueError):
            return Response(
                {"detail": "Artículo no encontrado o deshabilitado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if article.responsible_author_id == request.user.id:
            return Response(
                {"detail": AUTHOR_ASSIGNMENT_CONFLICT},
                status=status.HTTP_403_FORBIDDEN,
            )

        candidates = get_balanced_reviewer_suggestions(article)
        return Response(
            ReviewerSuggestionSerializer(candidates, many=True).data,
            status=status.HTTP_200_OK,
        )


class EvaluateArticleView(APIView):
    """
    GCDC-165 (HU-13): Registra la evaluación de un jurado asignado y actualiza
    el estado del artículo cuando se completan los 3 votos.
    """

    permission_classes = [IsAuthenticated, IsAssignedReviewer]

    def post(self, request):
        serializer = EvaluationCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        evaluation, article_status, total_evaluations = (
            ConsensusDecisionService.register_evaluation(
                user=request.user,
                version=validated["version"],
                originality_score=validated["originality_score"],
                technical_quality_score=validated["technical_quality_score"],
                relevance_score=validated["relevance_score"],
                comments=validated["comments"],
                decision=validated["decision"],
            )
        )

        data = EvaluationOutputSerializer(evaluation).data
        data["article_status"] = article_status
        data["total_evaluations"] = total_evaluations
        return Response(data, status=status.HTTP_201_CREATED)


class MyReviewerAssignmentsView(APIView):
    """
    HU-13: Lista las asignaciones de artículos del jurado autenticado junto con
    su versión más reciente, fecha límite de evaluación y su evaluación (si existe).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        deadline = (
            Conference.objects.order_by("-event_start_date")
            .values_list("evaluation_deadline", flat=True)
            .first()
        )
        review_deadline = deadline.isoformat() if deadline else "2026-12-31"

        assignments = (
            ArticleReviewer.objects.filter(
                reviewer=request.user,
                article__is_enabled=True,
            )
            .select_related("article", "article__thematic_line")
            .prefetch_related(
                "article__versions",
                "article__reviewer_assignments",
                "article__presentation_approvals",
                "evaluations",
            )
            .order_by("-assigned_at")
        )

        payload = []
        for assignment in assignments:
            versions = list(assignment.article.versions.all())
            if not versions:
                continue
            latest_version = max(versions, key=lambda v: v.version_number)
            initial_versions = [
                v for v in versions if v.stage == VersionStage.INICIAL
            ]
            initial_version = (
                max(initial_versions, key=lambda v: v.version_number)
                if initial_versions
                else None
            )
            corrected_versions = [
                v for v in versions if v.stage == VersionStage.CORREGIDA_PRESENTACION
            ]
            corrected_version = (
                max(corrected_versions, key=lambda v: v.version_number)
                if corrected_versions
                else None
            )

            evaluations = list(assignment.evaluations.all())
            existing_eval = next(
                (ev for ev in evaluations if ev.version_id == latest_version.id),
                None,
            )
            if existing_eval is None and initial_version is not None:
                existing_eval = next(
                    (ev for ev in evaluations if ev.version_id == initial_version.id),
                    None,
                )
            if existing_eval is None and evaluations:
                existing_eval = max(evaluations, key=lambda ev: ev.id)

            eval_data = (
                EvaluationOutputSerializer(existing_eval).data
                if existing_eval is not None
                else None
            )

            total_reviewers = len(list(assignment.article.reviewer_assignments.all()))
            approved_count = 0
            my_presentation_aval = None
            if corrected_version is not None:
                version_approvals = [
                    ap
                    for ap in assignment.article.presentation_approvals.all()
                    if ap.version_id == corrected_version.id
                ]
                approved_count = sum(
                    1
                    for ap in version_approvals
                    if ap.status == PresentationApprovalStatus.AVALADO
                )
                my_ap = next(
                    (
                        ap
                        for ap in version_approvals
                        if ap.assignment_id == assignment.id
                        and ap.status != PresentationApprovalStatus.PENDIENTE
                    ),
                    None,
                )
                if my_ap is not None:
                    my_presentation_aval = my_ap.status

            payload.append(
                {
                    "id": assignment.id,
                    "article_id": assignment.article_id,
                    "article_title": assignment.article.title,
                    "thematic_line": assignment.article.thematic_line.name,
                    "review_deadline": review_deadline,
                    "version_id": latest_version.id,
                    "version_number": latest_version.version_number,
                    "article_status": assignment.article.status,
                    "evaluation": eval_data,
                    "has_evaluated": bool(evaluations),
                    "initial_version_number": (
                        initial_version.version_number if initial_version else None
                    ),
                    "corrected_version_number": (
                        corrected_version.version_number if corrected_version else None
                    ),
                    "has_corrected_version": corrected_version is not None,
                    "presentation_aval_approved_count": approved_count,
                    "presentation_aval_total_reviewers": total_reviewers,
                    "my_presentation_aval": my_presentation_aval,
                }
            )

        return Response(payload, status=status.HTTP_200_OK)


class ArticleEvaluationSummaryView(APIView):
    """
    HU-13: Resumen de progreso de evaluaciones de un artículo para mostrar en el detalle.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, article_id):
        article = (
            Article.objects.filter(pk=article_id, is_enabled=True)
            .only("id", "status")
            .first()
        )
        if article is None:
            return Response(
                {"detail": "Artículo no encontrado o deshabilitado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        assigned_count = ArticleReviewer.objects.filter(article_id=article.id).count()
        latest_version = (
            ArticleVersion.objects.filter(article_id=article.id)
            .order_by("-version_number")
            .only("id")
            .first()
        )
        completed_count = (
            Evaluation.objects.filter(version_id=latest_version.id).count()
            if latest_version is not None
            else 0
        )
        verdict = (
            article.status
            if article.status in (ArticleStatus.ACEPTADO, ArticleStatus.RECHAZADO)
            else None
        )

        return Response(
            {
                "article_id": article.id,
                "assigned_count": assigned_count,
                "completed_count": completed_count,
                "verdict": verdict,
                "article_status": article.status,
            },
            status=status.HTTP_200_OK,
        )


class ArticlePresentationAvalSummaryView(APIView):
    """
    HU-14 (GCDC-168): Resumen del estado de corrección y aval de presentación
    de un artículo (versiones inicial/corregida, plazo y votos registrados).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, article_id):
        article = (
            Article.objects.filter(pk=article_id)
            .only("id", "title", "status", "is_enabled", "responsible_author_id")
            .first()
        )
        if article is None:
            return Response(
                {"detail": "Artículo no encontrado."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = request.user
        is_owner = article.responsible_author_id == user.id
        is_assigned = ArticleReviewer.objects.filter(
            article_id=article.id, reviewer_id=user.id
        ).exists()
        is_privileged = user.has_role(RoleName.COMITE) or user.has_role(RoleName.ADMIN)
        if not (is_owner or is_assigned or is_privileged):
            return Response(
                {"detail": "No tienes permiso para consultar el aval de presentación de este artículo."},
                status=status.HTTP_403_FORBIDDEN,
            )

        deadline = (
            Conference.objects.order_by("-event_start_date")
            .values_list("presentation_version_deadline", flat=True)
            .first()
        )
        today = timezone.now().astimezone(BOGOTA).date()
        is_deadline_expired = bool(deadline and today > deadline)

        initial_version = (
            ArticleVersion.objects.filter(
                article_id=article.id, stage=VersionStage.INICIAL
            )
            .order_by("-version_number")
            .first()
        )
        corrected_version = (
            ArticleVersion.objects.filter(
                article_id=article.id, stage=VersionStage.CORREGIDA_PRESENTACION
            )
            .order_by("-version_number")
            .first()
        )

        total_reviewers, approved_count, rejected_count, pending_count = (
            _presentation_aval_counts(article.id, corrected_version)
        )

        my_approval = None
        approvals = []
        if corrected_version is not None:
            recorded = (
                PresentacionAval.objects.filter(version_id=corrected_version.id)
                .exclude(status=PresentationApprovalStatus.PENDIENTE)
                .select_related("assignment__reviewer")
                .order_by("recorded_at", "id")
            )
            for item in recorded:
                approvals.append(
                    {
                        "id": item.id,
                        "reviewer_name": item.assignment.reviewer.full_name,
                        "decision": item.status,
                        "comments": item.comments,
                        "recorded_at": item.recorded_at,
                    }
                )
                if item.assignment.reviewer_id == user.id:
                    my_approval = {
                        "id": item.id,
                        "decision": item.status,
                        "comments": item.comments,
                        "recorded_at": item.recorded_at,
                        "version_id": item.version_id,
                    }

        return Response(
            {
                "article_id": article.id,
                "article_title": article.title,
                "article_status": article.status,
                "is_enabled": article.is_enabled,
                "presentation_version_deadline": deadline.isoformat() if deadline else None,
                "is_deadline_expired": is_deadline_expired,
                "initial_version": _serialize_article_version(initial_version),
                "corrected_version": _serialize_article_version(corrected_version),
                "has_corrected_version": corrected_version is not None,
                "total_reviewers": total_reviewers,
                "approved_count": approved_count,
                "rejected_count": rejected_count,
                "pending_count": pending_count,
                "my_approval": my_approval,
                "approvals": approvals,
            },
            status=status.HTTP_200_OK,
        )


class PresentationAvalView(APIView):
    """Registra el aval individual de un jurado para la corrección más reciente."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.headers.get("X-Active-Role") == RoleName.AUTOR:
            return Response(
                {
                    "detail": (
                        "No puedes registrar aval de presentación con el rol activo AUTOR."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = PresentationAvalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approval, article_status = PresentationAvalService.record_approval(
            user=request.user, **serializer.validated_data,
        )
        total_reviewers, approved_count, rejected_count, _pending = (
            _presentation_aval_counts(approval.article_id, approval.version)
        )
        return Response(
            {
                "id": approval.id,
                "article_id": approval.article_id,
                "version_id": approval.version_id,
                "decision": approval.status,
                "comments": approval.comments,
                "recorded_at": approval.recorded_at,
                "article_status": article_status,
                "approved_count": approved_count,
                "rejected_count": rejected_count,
                "total_reviewers": total_reviewers,
            },
            status=status.HTTP_201_CREATED,
        )


class PublicationAvalView(APIView):
    """GCDC-173 (HU-15): Registra el aval de publicación del Comité Científico."""

    permission_classes = [IsAuthenticated, IsAdminOrCommittee]

    def post(self, request):
        if request.headers.get("X-Active-Role") == RoleName.AUTOR:
            return Response(
                {
                    "detail": (
                        "No puedes otorgar aval de publicación con el rol activo AUTOR."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = PublicationAvalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        approval, created, article_status = PublicationAvalService.record_approval(
            user=request.user,
            article_id=validated["article_id"],
            is_approved=validated["is_approved"],
        )

        return Response(
            {
                "id": approval.id,
                "article_id": approval.article_id,
                "version_id": approval.version_id,
                "is_approved": approval.is_approved,
                "approved_at": approval.approved_at,
                "article_status": article_status,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
