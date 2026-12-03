from django.db import transaction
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


AUTHOR_ASSIGNMENT_CONFLICT = (
    "No puedes asignar jurados a un artículo del que eres autor responsable (conflicto de interés)."
)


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
            .prefetch_related("article__versions", "evaluations")
            .order_by("-assigned_at")
        )

        payload = []
        for assignment in assignments:
            versions = list(assignment.article.versions.all())
            if not versions:
                continue
            latest_version = max(versions, key=lambda v: v.version_number)
            evaluations = list(assignment.evaluations.all())

            existing_eval = next(
                (
                    ev
                    for ev in evaluations
                    if ev.version_id == latest_version.id
                ),
                None,
            )

            eval_data = (
                EvaluationOutputSerializer(existing_eval).data
                if existing_eval is not None
                else None
            )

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


class PresentationAvalView(APIView):
    """Registra el aval individual de un jurado para la corrección más reciente."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PresentationAvalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approval, article_status = PresentationAvalService.record_approval(
            user=request.user, **serializer.validated_data,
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
