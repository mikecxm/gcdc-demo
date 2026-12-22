from rest_framework import serializers

from .models import Conference


class ConferenceConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conference
        fields = (
            "id",
            "edition_name",
            "submission_deadline",
            "evaluation_deadline",
            "presentation_version_deadline",
            "publication_version_deadline",
            "event_start_date",
            "event_end_date",
            "talk_duration_minutes",
        )
        read_only_fields = ("id",)

    def validate(self, attrs):
        start_date = attrs.get(
            "event_start_date",
            getattr(self.instance, "event_start_date", None),
        )
        end_date = attrs.get(
            "event_end_date",
            getattr(self.instance, "event_end_date", None),
        )
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError(
                {"event_end_date": "La fecha de fin debe ser igual o posterior al inicio."}
            )
        return attrs
