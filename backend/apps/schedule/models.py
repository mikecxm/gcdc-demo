from datetime import time

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.conferences.models import Article


class ConferenciaConfig(models.Model):
    """Configuración de fechas, duración de ponencias y franjas horarias del evento."""

    fecha_inicio_evento_lunes = models.DateField(_("fecha inicio evento (lunes)"))
    fecha_fin_evento_viernes = models.DateField(_("fecha fin evento (viernes)"))
    duracion_ponencia_minutos = models.PositiveIntegerField(
        _("duración de ponencia (minutos)"), default=45
    )
    hora_inicio_jornada = models.TimeField(
        _("hora inicio de jornada"), default=time(8, 0)
    )
    hora_fin_jornada = models.TimeField(
        _("hora fin de jornada"), default=time(18, 0)
    )
    hora_inicio_almuerzo = models.TimeField(_("hora inicio de almuerzo"))
    hora_fin_almuerzo = models.TimeField(_("hora fin de almuerzo"))

    class Meta:
        db_table = "conferencia_agenda_config"
        verbose_name = _("configuración de agenda")
        verbose_name_plural = _("configuraciones de agenda")

    def __str__(self):
        return (
            f"Agenda {self.fecha_inicio_evento_lunes} - "
            f"{self.fecha_fin_evento_viernes}"
        )


class Sala(models.Model):
    """Sala física o virtual asignada para ponencias de la conferencia."""

    id_sala = models.BigAutoField(primary_key=True)
    id_conferencia = models.ForeignKey(
        ConferenciaConfig,
        on_delete=models.CASCADE,
        related_name="salas",
        verbose_name=_("conferencia"),
    )
    nombre_sala = models.CharField(_("nombre de la sala"), max_length=120)
    capacidad = models.PositiveIntegerField(_("capacidad"))

    class Meta:
        db_table = "sala_conferencia"
        verbose_name = _("sala")
        verbose_name_plural = _("salas")
        ordering = ["nombre_sala"]

    def __str__(self):
        return f"{self.nombre_sala} (cap. {self.capacidad})"


class Agenda(models.Model):
    """Metadatos de publicación de la agenda oficial."""

    is_published = models.BooleanField(_("publicada"), default=False)
    published_at = models.DateTimeField(
        _("fecha de publicación"), null=True, blank=True
    )
    version = models.PositiveIntegerField(_("versión"), default=1)

    class Meta:
        db_table = "agenda"
        verbose_name = _("agenda")
        verbose_name_plural = _("agendas")


class AgendaSesion(models.Model):
    """Sesión programada para un artículo con aval para presentación."""

    articulo = models.OneToOneField(
        Article,
        on_delete=models.CASCADE,
        related_name="agenda_session",
        verbose_name=_("artículo"),
    )
    sala = models.ForeignKey(
        Sala,
        on_delete=models.CASCADE,
        related_name="sesiones",
        verbose_name=_("sala"),
    )
    dia_semana = models.DateField(_("día de la semana"))
    hora_inicio = models.TimeField(_("hora de inicio"))
    hora_fin = models.TimeField(_("hora de fin"))
    agenda_publicada = models.BooleanField(_("agenda publicada"), default=False)

    class Meta:
        db_table = "agenda_sesion"
        verbose_name = _("sesión de agenda")
        verbose_name_plural = _("sesiones de agenda")
        ordering = ["dia_semana", "hora_inicio", "sala"]
        constraints = [
            models.UniqueConstraint(
                fields=["sala", "dia_semana", "hora_inicio"],
                name="unique_room_day_time_session",
            )
        ]
        indexes = [
            models.Index(
                fields=["dia_semana", "hora_inicio"],
                name="idx_agenda_dia_hora_inicio",
            )
        ]

    def __str__(self):
        return f"{self.dia_semana} {self.hora_inicio} - {self.sala.nombre_sala}"
