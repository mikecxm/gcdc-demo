from rest_framework import serializers


class CriteriaAveragesSerializer(serializers.Serializer):
    originality = serializers.FloatField()
    technical_quality = serializers.FloatField()
    relevance = serializers.FloatField()


class AuthorArticleMetricSerializer(serializers.Serializer):
    article_id = serializers.IntegerField()
    title = serializers.CharField()
    thematic_line = serializers.CharField()
    status = serializers.CharField()
    role = serializers.CharField()
    submitted_at = serializers.DateTimeField()
    evaluations_count = serializers.IntegerField()
    criteria_averages = CriteriaAveragesSerializer(allow_null=True)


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

    total_articles = serializers.IntegerField()
    status_summary = serializers.DictField(child=serializers.IntegerField())
    radar_averages = CriteriaAveragesSerializer()
    deadlines = AuthorDeadlinesSerializer()
    articles = AuthorArticleMetricSerializer(many=True)
