from decimal import Decimal

from rest_framework import serializers

from apps.conferences.models import (
    ArticleReviewer,
    ArticleVersion,
    Decision,
    Evaluation,
)


class ReviewerAssignmentInputSerializer(serializers.Serializer):
    """
    GCDC-161 (HU-12): Validación de entrada para la asignación de jurados.
    Recibe el ID del artículo y una lista de exactamente 3 IDs de jurados.
    """

    article_id = serializers.IntegerField()
    reviewer_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=3,
        max_length=3,
        help_text="Lista de exactamente 3 IDs de miembros del comité a asignar como jurados.",
    )

    def validate_reviewer_ids(self, value):
        if len(set(value)) != 3:
            raise serializers.ValidationError(
                "Los 3 jurados deben ser personas distintas (IDs duplicados)."
            )
        return value


class ReviewerAssignmentOutputSerializer(serializers.ModelSerializer):
    """Respuesta de cada asignación de jurado creada."""

    reviewer_id = serializers.IntegerField(source="reviewer.id")
    reviewer_email = serializers.EmailField(source="reviewer.email")
    reviewer_name = serializers.CharField(source="reviewer.full_name")

    class Meta:
        model = ArticleReviewer
        fields = [
            "id",
            "reviewer_id",
            "reviewer_email",
            "reviewer_name",
            "assigned_at",
        ]
        read_only_fields = fields


class ReviewerSuggestionSerializer(serializers.Serializer):
    """Respuesta para las sugerencias de jurados balanceados."""

    id = serializers.IntegerField()
    email = serializers.EmailField()
    full_name = serializers.CharField()
    affiliation = serializers.CharField()
    current_assignments = serializers.IntegerField(
        help_text="Cantidad actual de artículos asignados como jurado."
    )
    thematic_affinity = serializers.IntegerField(
        help_text="Cantidad de artículos ya evaluados en la misma línea temática.",
        default=0,
    )


class EvaluationCreateSerializer(serializers.Serializer):
    """
    GCDC-165 (HU-13): Validación de entrada para registrar la evaluación
    de un jurado sobre la versión de un artículo.
    """

    version_id = serializers.IntegerField(required=False)
    article_id = serializers.IntegerField(required=False)
    originality_score = serializers.DecimalField(
        max_digits=3,
        decimal_places=1,
        min_value=Decimal("1.0"),
        max_value=Decimal("5.0"),
    )
    technical_quality_score = serializers.DecimalField(
        max_digits=3,
        decimal_places=1,
        min_value=Decimal("1.0"),
        max_value=Decimal("5.0"),
    )
    relevance_score = serializers.DecimalField(
        max_digits=3,
        decimal_places=1,
        min_value=Decimal("1.0"),
        max_value=Decimal("5.0"),
    )
    comments = serializers.CharField(min_length=30, trim_whitespace=True)
    decision = serializers.ChoiceField(
        choices=[
            (Decision.ACEPTADO, "Aceptado"),
            (Decision.RECHAZADO, "Rechazado"),
        ]
    )

    def validate(self, attrs):
        version_id = attrs.get("version_id")
        article_id = attrs.get("article_id")

        if version_id is None and article_id is None:
            raise serializers.ValidationError(
                {"detail": "Se requiere version_id o article_id para registrar la evaluación."}
            )

        if version_id is not None:
            version = (
                ArticleVersion.objects.select_related("article")
                .filter(pk=version_id)
                .first()
            )
        else:
            version = (
                ArticleVersion.objects.select_related("article")
                .filter(article_id=article_id)
                .order_by("-version_number")
                .first()
            )

        if version is None:
            raise serializers.ValidationError(
                {"detail": "No se encontró una versión válida del artículo."}
            )

        request = self.context.get("request")
        assignment = (
            ArticleReviewer.objects.filter(
                article_id=version.article_id,
                reviewer_id=request.user.id,
            )
            .only("id", "article_id", "reviewer_id")
            .first()
        )
        if assignment is None:
            raise serializers.ValidationError(
                {"detail": "No tienes una asignación vigente para este artículo."}
            )

        if Evaluation.objects.filter(
            version_id=version.id, assignment_id=assignment.id
        ).exists():
            raise serializers.ValidationError(
                {"detail": "Ya registraste una evaluación para esta versión del artículo."}
            )

        attrs["version"] = version
        attrs["assignment"] = assignment
        return attrs


class EvaluationOutputSerializer(serializers.ModelSerializer):
    """Respuesta serializada de una evaluación registrada por un jurado."""

    version_id = serializers.IntegerField(read_only=True)
    article_id = serializers.IntegerField(source="version.article_id", read_only=True)
    reviewer_id = serializers.IntegerField(
        source="assignment.reviewer_id", read_only=True
    )

    class Meta:
        model = Evaluation
        fields = [
            "id",
            "version_id",
            "article_id",
            "reviewer_id",
            "originality_score",
            "technical_quality_score",
            "relevance_score",
            "comments",
            "decision",
            "evaluated_at",
        ]
        read_only_fields = fields


class PresentationAvalSerializer(serializers.Serializer):
    article_id = serializers.IntegerField(min_value=1)
    decision = serializers.ChoiceField(choices=[Decision.AVALADO, Decision.NO_AVALADO])
    comments = serializers.CharField(trim_whitespace=True)


class PublicationAvalSerializer(serializers.Serializer):
    """GCDC-173 (HU-15): Entrada para registrar el aval de publicación."""

    article_id = serializers.IntegerField()
    is_approved = serializers.BooleanField(default=True)
