from datetime import time, timedelta

from rest_framework import serializers

from .models import AgendaSesion, ConferenciaConfig


class SalaInputSerializer(serializers.Serializer):
    """Sala de la conferencia recibida en la configuración de agenda."""

    nombre_sala = serializers.CharField(max_length=120, trim_whitespace=True)
    capacidad = serializers.IntegerField(min_value=1)


class ScheduleGenerateInputSerializer(serializers.Serializer):
    """
    HU-16 (GCDC-21): Configuración de entrada para generar la agenda inteligente.
    """

    config_id = serializers.IntegerField(required=False, min_value=1)
    fecha_inicio_evento_lunes = serializers.DateField()
    fecha_fin_evento_viernes = serializers.DateField()
    duracion_ponencia_minutos = serializers.IntegerField(default=45, min_value=1)
    hora_inicio_jornada = serializers.TimeField(default=time(8, 0))
    hora_fin_jornada = serializers.TimeField(default=time(18, 0))
    hora_inicio_almuerzo = serializers.TimeField()
    hora_fin_almuerzo = serializers.TimeField()
    salas = SalaInputSerializer(many=True, allow_empty=False)

    def validate_config_id(self, value):
        if not ConferenciaConfig.objects.filter(pk=value).exists():
            raise serializers.ValidationError(
                "La configuración de agenda indicada no existe."
            )
        return value

    def validate(self, attrs):
        start_date = attrs["fecha_inicio_evento_lunes"]
        end_date = attrs["fecha_fin_evento_viernes"]
        if end_date < start_date:
            raise serializers.ValidationError(
                {
                    "fecha_fin_evento_viernes": (
                        "La fecha de fin debe ser mayor o igual a la fecha de inicio."
                    )
                }
            )

        # Verificar que exista al menos un día hábil (lunes a viernes) en el rango
        has_weekday = False
        current = start_date
        while current <= end_date:
            if current.weekday() < 5:
                has_weekday = True
                break
            current += timedelta(days=1)
        if not has_weekday:
            raise serializers.ValidationError(
                {"detail": "El rango de fechas debe incluir al menos un día entre lunes y viernes."}
            )

        work_start = attrs["hora_inicio_jornada"]
        work_end = attrs["hora_fin_jornada"]
        lunch_start = attrs["hora_inicio_almuerzo"]
        lunch_end = attrs["hora_fin_almuerzo"]

        if work_end <= work_start:
            raise serializers.ValidationError(
                {"hora_fin_jornada": "La hora de fin de jornada debe ser posterior a la de inicio."}
            )

        if lunch_end <= lunch_start:
            raise serializers.ValidationError(
                {"hora_fin_almuerzo": "La hora de fin de almuerzo debe ser posterior a la de inicio."}
            )

        if lunch_start < work_start or lunch_end > work_end:
            raise serializers.ValidationError(
                {
                    "hora_inicio_almuerzo": (
                        "La franja de almuerzo debe estar contenida dentro de la jornada laboral."
                    )
                }
            )

        return attrs


class AgendaSesionOutputSerializer(serializers.ModelSerializer):
    """Serializador de salida para cada sesión programada en la agenda."""

    articulo_id = serializers.IntegerField(source="articulo.id", read_only=True)
    titulo_articulo = serializers.CharField(source="articulo.title", read_only=True)
    linea_tematica = serializers.CharField(
        source="articulo.thematic_line.name", read_only=True
    )
    autor_responsable = serializers.CharField(
        source="articulo.responsible_author.full_name", read_only=True
    )
    sala_id = serializers.IntegerField(source="sala.id_sala", read_only=True)
    nombre_sala = serializers.CharField(source="sala.nombre_sala", read_only=True)

    class Meta:
        model = AgendaSesion
        fields = [
            "id",
            "articulo_id",
            "titulo_articulo",
            "linea_tematica",
            "autor_responsable",
            "sala_id",
            "nombre_sala",
            "dia_semana",
            "hora_inicio",
            "hora_fin",
            "agenda_publicada",
        ]
        read_only_fields = fields


class SessionReassignInputSerializer(serializers.Serializer):
    """
    HU-17 (GCDC-181): Entrada para reubicar manualmente una sesión de agenda.
    """

    sala_id = serializers.IntegerField(min_value=1)
    dia_semana = serializers.DateField()
    hora_inicio = serializers.TimeField()
    hora_fin = serializers.TimeField()

    def validate(self, attrs):
        if attrs["hora_fin"] <= attrs["hora_inicio"]:
            raise serializers.ValidationError(
                {"hora_fin": "La hora de fin debe ser posterior a la hora de inicio."}
            )
        return attrs
