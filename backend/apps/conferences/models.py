from django.conf import settings
from django.db import models
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _


class ThematicLine(models.Model):
    """Línea temática oficial de la conferencia (son 5, lista cerrada)."""

    name = models.CharField(_("nombre"), max_length=100, unique=True)

    class Meta:
        db_table = "linea_tematica"
        verbose_name = _("línea temática")
        verbose_name_plural = _("líneas temáticas")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Conference(models.Model):
    """Configuración de una edición de la conferencia y sus fechas límite."""

    edition_name = models.CharField(_("nombre de la edición"), max_length=100)
    submission_deadline = models.DateField(_("fecha límite de postulación"))
    evaluation_deadline = models.DateField(_("fecha límite de evaluación"))
    presentation_version_deadline = models.DateField(
        _("fecha límite de versión para presentación")
    )
    publication_version_deadline = models.DateField(
        _("fecha límite de versión para publicación")
    )
    event_start_date = models.DateField(_("inicio del evento"))
    event_end_date = models.DateField(_("fin del evento"))
    talk_duration_minutes = models.PositiveIntegerField(
        _("duración de cada ponencia (minutos)"), default=45
    )

    class Meta:
        db_table = "conferencia_conf"
        verbose_name = _("conferencia")
        verbose_name_plural = _("conferencias")
        ordering = ["-event_start_date"]

    def __str__(self):
        return self.edition_name


class ArticleStatus(models.TextChoices):
    POSTULADO = "POSTULADO", _("Postulado")
    EN_REVISION = "EN_REVISION", _("En revisión")
    ACEPTADO = "ACEPTADO", _("Aceptado")
    RECHAZADO = "RECHAZADO", _("Rechazado")
    AVAL_PRESENTACION = "AVAL_PRESENTACION", _("Con aval para presentación")
    AVAL_PUBLICACION = "AVAL_PUBLICACION", _("Con aval para publicación")
    DESHABILITADO = "DESHABILITADO", _("Deshabilitado")


class Article(models.Model):
    """Artículo postulado a la conferencia."""

    title = models.CharField(_("título"), max_length=255)
    abstract = models.TextField(_("resumen"))
    keywords = models.CharField(_("palabras clave"), max_length=255)
    thematic_line = models.ForeignKey(
        ThematicLine,
        on_delete=models.PROTECT,
        related_name="articles",
        verbose_name=_("línea temática"),
    )
    responsible_author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="articles",
        verbose_name=_("autor responsable"),
    )
    status = models.CharField(
        _("estado"),
        max_length=20,
        choices=ArticleStatus.choices,
        default=ArticleStatus.POSTULADO,
    )
    is_enabled = models.BooleanField(_("habilitado"), default=True, db_index=True)
    disabled_reason = models.TextField(
        _("motivo de deshabilitación"), null=True, blank=True
    )
    disabled_at = models.DateTimeField(
        _("fecha de deshabilitación"), null=True, blank=True
    )
    is_permanently_disabled = models.BooleanField(
        _("deshabilitado de forma irreversible"), default=False
    )
    submitted_at = models.DateTimeField(_("fecha de postulación"), auto_now_add=True)

    class Meta:
        db_table = "articulo"
        verbose_name = _("artículo")
        verbose_name_plural = _("artículos")
        ordering = ["-submitted_at"]
        indexes = [
            models.Index(fields=["status"], name="articulo_status_idx"),
            models.Index(
                fields=["is_enabled", "thematic_line", "status"],
                name="idx_art_enabled_topic_status",
            ),
            models.Index(
                fields=["responsible_author", "is_enabled"],
                name="idx_art_author_enabled",
            ),
        ]

    def __str__(self):
        return self.title


class CoAuthor(models.Model):
    """Coautor de un artículo. No necesita cuenta en la plataforma."""

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="coauthors",
        verbose_name=_("artículo"),
    )
    full_name = models.CharField(_("nombre completo"), max_length=255)
    email = models.EmailField(_("correo electrónico"))
    affiliation = models.CharField(_("afiliación universitaria"), max_length=255)
    is_corresponding_author = models.BooleanField(
        _("es autor de correspondencia"), default=False
    )

    class Meta:
        db_table = "coautor_articulo"
        verbose_name = _("coautor")
        verbose_name_plural = _("coautores")

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

class VersionStage(models.TextChoices):
    INICIAL = "INICIAL", _("Versión inicial")
    CORREGIDA_PRESENTACION = "CORREGIDA_PRESENTACION", _("Corregida para presentación")
    FINAL_PUBLICACION = "FINAL_PUBLICACION", _("Final para publicación")


class ArticleVersion(models.Model):
    """Cada PDF subido de un artículo (historial de versiones)."""

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="versions",
        verbose_name=_("artículo"),
    )
    version_number = models.PositiveIntegerField(_("número de versión"))
    stage = models.CharField(
        _("etapa"),
        max_length=30,
        choices=VersionStage.choices,
        default=VersionStage.INICIAL,
    )
    pdf_url = models.URLField(_("URL del PDF"), max_length=500)
    final_pdf = models.URLField(
        _("PDF final"),
        max_length=500,
        blank=True,
        default="",
    )
    copyrightpdf = models.URLField(
        _("PDF de cesión de copyright"),
        max_length=500,
        blank=True,
        default="",
    )
    uploaded_at = models.DateTimeField(_("fecha de subida"), auto_now_add=True)

    class Meta:
        db_table = "version_articulo"
        verbose_name = _("versión de artículo")
        verbose_name_plural = _("versiones de artículo")
        ordering = ["article", "version_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["article", "version_number"],
                name="version_articulo_unique",
            ),
        ]

    def __str__(self):
        return f"{self.article.title} - v{self.version_number}"


class PublicacionAval(models.Model):
    """Aval de publicación asociado a la versión final de un artículo."""

    article = models.OneToOneField(
        Article,
        on_delete=models.CASCADE,
        related_name="publication_approval",
        verbose_name=_("artículo"),
    )
    version = models.ForeignKey(
        ArticleVersion,
        on_delete=models.PROTECT,
        related_name="publication_approvals",
        verbose_name=_("versión final"),
    )
    is_approved = models.BooleanField(_("aprobado"), default=False)
    approved_at = models.DateTimeField(_("fecha de aprobación"), null=True, blank=True)
    created_at = models.DateTimeField(_("fecha de creación"), auto_now_add=True)

    class Meta:
        db_table = "publicacion_aval"
        verbose_name = _("aval de publicación")
        verbose_name_plural = _("avales de publicación")
        ordering = ["-created_at"]

    def __str__(self):
        return f"Aval de publicación - {self.article.title}"


class ArticleMetadataAudit(models.Model):
    """Histórico de auditoría de cambios registrados en artículos."""

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="metadata_audits",
        verbose_name=_("artículo"),
    )
    field_name = models.CharField(_("nombre del campo"), max_length=50)
    old_value = models.TextField(_("valor anterior"), null=True, blank=True)
    new_value = models.TextField(_("valor nuevo"), null=True, blank=True)
    modified_at = models.DateTimeField(
        _("fecha de modificación"), auto_now_add=True, db_index=True
    )

    class Meta:
        db_table = "auditoria_metadatos_articulo"
        verbose_name = _("auditoría de metadatos de artículo")
        verbose_name_plural = _("auditorías de metadatos de artículo")
        ordering = ["-modified_at"]

    def __str__(self):
        return f"[{self.modified_at}] Artículo {self.article_id}: {self.field_name}"


@receiver(pre_save, sender=Article)
def audit_article_metadata(sender, instance, **kwargs):
    """
    GCDC-150 (HU-09): Audita automáticamente en base de datos cualquier
    modificación realizada sobre los metadatos del artículo ('title' y 'abstract').
    """
    if instance.pk:
        try:
            old = Article.objects.only("title", "abstract").get(pk=instance.pk)
        except Article.DoesNotExist:
            return

        for field_name in ("title", "abstract"):
            old_val = getattr(old, field_name, None)
            new_val = getattr(instance, field_name, None)
            if old_val != new_val:
                ArticleMetadataAudit.objects.create(
                    article=instance,
                    field_name=field_name,
                    old_value=old_val,
                    new_value=new_val,
                )

class ArticleReviewer(models.Model):
    """Asignación de un miembro del comité como jurado de un artículo.

    Cada artículo debe tener exactamente 3 jurados (se valida en la
    lógica de negocio), y un jurado no puede repetirse en el mismo artículo.
    """

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="reviewer_assignments",
        verbose_name=_("artículo"),
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewer_assignments",
        verbose_name=_("jurado"),
    )
    assigned_at = models.DateTimeField(_("fecha de asignación"), auto_now_add=True)

    class Meta:
        db_table = "asignacion_jurado"
        verbose_name = _("asignación de jurado")
        verbose_name_plural = _("asignaciones de jurado")
        constraints = [
            models.UniqueConstraint(
                fields=["article", "reviewer"],
                name="unique_article_reviewer",
            ),
        ]

    def __str__(self):
        return f"{self.reviewer.email} -> {self.article.title}"


class PresentationApprovalStatus(models.TextChoices):
    PENDIENTE = "PENDIENTE", _("Pendiente")
    AVALADO = "AVALADO", _("Avalado")
    NO_AVALADO = "NO_AVALADO", _("No avalado")


class PresentacionAval(models.Model):
    """Registro individual del aval del jurado para presentar un artículo."""

    # Los registros anteriores a HU-14 se conservan sin versión asociada.
    version = models.ForeignKey(
        ArticleVersion,
        on_delete=models.PROTECT,
        related_name="presentation_approvals",
        null=True,
        blank=True,
    )
    comments = models.TextField(_("comentarios técnicos"), blank=True, default="")

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
        related_name="presentation_approvals",
        verbose_name=_("artículo"),
    )
    assignment = models.ForeignKey(
        ArticleReviewer,
        on_delete=models.PROTECT,
        related_name="presentation_approvals",
        verbose_name=_("asignación del jurado"),
    )
    status = models.CharField(
        _("estado"),
        max_length=12,
        choices=PresentationApprovalStatus.choices,
        default=PresentationApprovalStatus.PENDIENTE,
    )
    recorded_at = models.DateTimeField(
        _("fecha de registro"),
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(
        _("fecha de creación"),
        auto_now_add=True,
    )

    class Meta:
        db_table = "presentacion_aval"
        verbose_name = _("aval de presentación")
        verbose_name_plural = _("avales de presentación")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["version", "assignment"],
                name="unique_version_presentation_assignment",
            ),
        ]

    def __str__(self):
        return f"{self.assignment.reviewer.email} - {self.status}"


class Decision(models.TextChoices):
    ACEPTADO = "ACEPTADO", _("Aceptado")
    RECHAZADO = "RECHAZADO", _("Rechazado")
    AVALADO = "AVALADO", _("Avalado")
    NO_AVALADO = "NO_AVALADO", _("No avalado")


class Evaluation(models.Model):
    """Evaluación de una versión de artículo hecha por un jurado asignado."""

    version = models.ForeignKey(
        ArticleVersion,
        on_delete=models.CASCADE,
        related_name="evaluations",
        verbose_name=_("versión"),
    )
    assignment = models.ForeignKey(
        ArticleReviewer,
        on_delete=models.CASCADE,
        related_name="evaluations",
        verbose_name=_("asignación"),
    )
    originality_score = models.DecimalField(
        _("calificación de originalidad"), max_digits=3, decimal_places=1
    )
    technical_quality_score = models.DecimalField(
        _("calificación de calidad técnica"), max_digits=3, decimal_places=1
    )
    relevance_score = models.DecimalField(
        _("calificación de pertinencia"), max_digits=3, decimal_places=1
    )
    comments = models.TextField(_("comentarios"))
    decision = models.CharField(
        _("dictamen"), max_length=12, choices=Decision.choices
    )
    evaluated_at = models.DateTimeField(_("fecha de evaluación"), auto_now_add=True)

    class Meta:
        db_table = "evaluacion_jurado"
        verbose_name = _("evaluación de jurado")
        verbose_name_plural = _("evaluaciones de jurado")
        constraints = [
            models.UniqueConstraint(
                fields=["version", "assignment"],
                name="unique_version_assignment_evaluation",
            ),
        ]

    def __str__(self):
        return f"{self.assignment} - {self.decision}"


# Alias de compatibilidad hacia atrás
JuryAssignment = ArticleReviewer
JuryEvaluation = Evaluation
Verdict = Decision
