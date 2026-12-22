from rest_framework import serializers

from apps.conferences.models import ArticleStatus


class CriteriaAveragesSerializer(serializers.Serializer):
    originality = serializers.FloatField()
    technical_quality = serializers.FloatField()
    relevance = serializers.FloatField()


class AuthorEvaluationDimensionSerializer(serializers.Serializer):
    score = serializers.FloatField()
    max_score = serializers.FloatField()


class AuthorOfficialEvaluationSerializer(serializers.Serializer):
    originality = AuthorEvaluationDimensionSerializer()
    technical_quality = AuthorEvaluationDimensionSerializer()
    relevance = AuthorEvaluationDimensionSerializer()


class AuthorTimelineEventSerializer(serializers.Serializer):
    id = serializers.CharField()
    label = serializers.CharField()
    date = serializers.DateTimeField(allow_null=True)
    status = serializers.ChoiceField(choices=["COMPLETED", "CURRENT", "PENDING"])


class AuthorDeadlineSerializer(serializers.Serializer):
    due_at = serializers.DateField(allow_null=True)
    completed_at = serializers.DateTimeField(allow_null=True)


class AuthorArticleDeadlinesSerializer(serializers.Serializer):
    corrected_version = AuthorDeadlineSerializer()
    final_submission = AuthorDeadlineSerializer()


class AuthorPermissionsSerializer(serializers.Serializer):
    can_submit_correction = serializers.BooleanField()
    can_submit_final = serializers.BooleanField()


class AuthorFeedbackSerializer(serializers.Serializer):
    id = serializers.CharField()
    message = serializers.CharField()
    created_at = serializers.DateTimeField()


class AuthorArticleMetricSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    article_id = serializers.IntegerField()
    title = serializers.CharField()
    thematic_line = serializers.CharField()
    status = serializers.CharField()
    role = serializers.CharField()
    submitted_at = serializers.DateTimeField()
    evaluations_count = serializers.IntegerField()
    criteria_averages = CriteriaAveragesSerializer(allow_null=True)
    current_stage = serializers.CharField()
    timeline = AuthorTimelineEventSerializer(many=True)
    deadlines = AuthorArticleDeadlinesSerializer()
    evaluation = AuthorOfficialEvaluationSerializer(allow_null=True)
    feedback = AuthorFeedbackSerializer(many=True)
    permissions = AuthorPermissionsSerializer()


class AuthorDeadlinesSerializer(serializers.Serializer):
    edition_name = serializers.CharField(allow_null=True)
    submission_deadline = serializers.DateField(allow_null=True)
    evaluation_deadline = serializers.DateField(allow_null=True)
    presentation_version_deadline = serializers.DateField(allow_null=True)
    publication_version_deadline = serializers.DateField(allow_null=True)
    event_start_date = serializers.DateField(allow_null=True)
    event_end_date = serializers.DateField(allow_null=True)


class AuthorMetricsSerializer(serializers.Serializer):
    """
    HU-20 (GCDC-193): Respuesta estructurada para línea de tiempo y gráfico
    de radar en el Dashboard para Autores.
    """

    generated_at = serializers.DateTimeField()
    total_articles = serializers.IntegerField()
    status_summary = serializers.DictField(child=serializers.IntegerField())
    radar_averages = CriteriaAveragesSerializer()
    deadlines = AuthorDeadlinesSerializer()
    articles = AuthorArticleMetricSerializer(many=True)


class EditorialStatusCountSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=ArticleStatus.choices)
    count = serializers.IntegerField(min_value=0)


class ThematicLineAnalyticsSerializer(serializers.Serializer):
    thematic_line_id = serializers.IntegerField(min_value=1)
    thematic_line = serializers.CharField()
    postulated_count = serializers.IntegerField(min_value=0)
    accepted_count = serializers.IntegerField(min_value=0)


class EvaluationProgressSerializer(serializers.Serializer):
    expected_total = serializers.IntegerField(min_value=0)
    completed_total = serializers.IntegerField(min_value=0)


class AdminDashboardAnalyticsSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    editorial_status_distribution = EditorialStatusCountSerializer(many=True)
    articles_by_thematic_line = ThematicLineAnalyticsSerializer(many=True)
    evaluation_progress = EvaluationProgressSerializer()
