from django.conf import settings
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class RoleName(models.TextChoices):
    ADMIN = "ADMIN", _("Administrador")
    COMITE = "COMITE", _("Comité")
    AUTOR = "AUTOR", _("Autor")


class Role(models.Model):
    name = models.CharField(
        _("nombre"), max_length=10, choices=RoleName.choices, unique=True
    )

    class Meta:
        db_table = "rol"
        verbose_name = _("rol")
        verbose_name_plural = _("roles")

    def __str__(self):
        return self.get_name_display()


class UserManager(BaseUserManager):
    """Manager personalizado: usa email en lugar de username."""

    use_in_migrations = True

    def _create_user(self, email, password, roles, **extra_fields):
        if not email:
            raise ValueError(_("El email es obligatorio."))
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        for role_name in roles:
            role, _created = Role.objects.get_or_create(name=role_name)
            UserRole.objects.get_or_create(user=user, role=role)
        return user

    def create_user(self, email, password=None, roles=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(
            email, password, roles or [RoleName.AUTOR], **extra_fields
        )

    def create_superuser(self, email, password=None, roles=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("El superusuario debe tener is_staff=True."))
        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("El superusuario debe tener is_superuser=True."))
        return self._create_user(
            email, password, roles or [RoleName.ADMIN], **extra_fields
        )


class SoftDeleteUserManager(UserManager):
    """Manager que devuelve únicamente usuarios activos no eliminados lógicamente."""

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(is_active=True, deleted_at__isnull=True)
        )


class CustomUser(AbstractUser):
    username = None  # Se elimina: el login es por email

    email = models.EmailField(
        _("correo electrónico"),
        unique=True,
        blank=False,
        null=False,
    )
    full_name = models.CharField(_("nombre completo"), max_length=255)
    affiliation = models.CharField(_("afiliación"), max_length=255, blank=True)
    bio = models.TextField(_("biografía"), null=True, blank=True)
    roles = models.ManyToManyField(
        Role,
        through="UserRole",
        related_name="users",
        verbose_name=_("roles"),
    )
    is_active = models.BooleanField(_("activo"), default=True)
    deleted_at = models.DateTimeField(_("eliminado en"), null=True, blank=True)
    created_at = models.DateTimeField(_("creado en"), auto_now_add=True)
    updated_at = models.DateTimeField(_("actualizado en"), auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "affiliation"]

    objects = UserManager()
    active_objects = SoftDeleteUserManager()
    all_objects = UserManager()

    class Meta:
        db_table = "custom_user"
        verbose_name = _("usuario")
        verbose_name_plural = _("usuarios")
        indexes = [
            models.Index(fields=["email"], name="idx_user_email"),
            models.Index(fields=["affiliation"], name="idx_user_affiliation"),
            models.Index(fields=["is_active", "email"], name="idx_user_active_email"),
        ]

    def __str__(self):
        return f"{self.full_name} <{self.email}>"

    def has_role(self, role_name):
        return self.user_roles.filter(role__name=role_name).exists()

    def soft_delete(self):
        """Baja lógica: asigna is_active=False, deleted_at=timezone.now() y persiste los cambios."""
        self.is_active = False
        self.deleted_at = timezone.now()
        self.save()


class UserRole(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="user_roles",
    )
    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="user_roles",
    )

    class Meta:
        db_table = "usuario_rol"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role"], name="usuario_rol_unique"
            ),
        ]
        indexes = [
            models.Index(fields=["role", "user"], name="idx_userrole_role_user"),
        ]

    def __str__(self):
        return f"{self.user.email} -> {self.role}"


class SocialAccount(models.Model):
    provider_id = models.CharField(
        _("identificador del proveedor"), max_length=255, unique=True
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="social_accounts",
        verbose_name=_("usuario"),
    )

    class Meta:
        db_table = "social_account"
        verbose_name = _("cuenta social")
        verbose_name_plural = _("cuentas sociales")

    def __str__(self):
        return f"{self.provider_id} -> {self.user.email}"


class PasswordResetPin(models.Model):
    """PIN de 6 dígitos para recuperar la contraseña.

    Reglas del informe: el PIN expira a los 10 minutos y se permiten
    máximo 3 intentos de validación. Se guarda su hash, no el PIN en claro.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_pins",
        verbose_name=_("usuario"),
    )
    pin_hash = models.CharField(_("hash del PIN"), max_length=128)
    expires_at = models.DateTimeField(_("expira en"))
    attempts = models.PositiveSmallIntegerField(_("intentos"), default=0)
    is_used = models.BooleanField(_("utilizado"), default=False)
    created_at = models.DateTimeField(_("creado en"), auto_now_add=True)

    class Meta:
        db_table = "pin_recuperacion"
        verbose_name = _("PIN de recuperación")
        verbose_name_plural = _("PIN de recuperación")
        ordering = ["-created_at"]

    def __str__(self):
        return f"PIN de {self.user.email} ({self.created_at:%Y-%m-%d %H:%M})"

    
class LoginAudit(models.Model):
    """Registro de cada intento de login (exitoso o fallido).

    No usa ForeignKey a CustomUser: también audita correos inexistentes.
    Se usa para el bloqueo temporal por fuerza bruta.
    """

    email = models.EmailField(_("correo electrónico"))
    ip_address = models.GenericIPAddressField(
        _("dirección IP"), null=True, blank=True
    )
    timestamp = models.DateTimeField(_("fecha y hora"), auto_now_add=True)
    is_successful = models.BooleanField(_("exitoso"), default=False)

    class Meta:
        db_table = "login_audit"
        verbose_name = _("intento de login")
        verbose_name_plural = _("intentos de login")
        indexes = [
            models.Index(
                fields=["email", "timestamp"], name="idx_loginaudit_email_ts"
            ),
        ]

    def __str__(self):
        estado = "OK" if self.is_successful else "FALLO"
        return f"{self.email} {estado} ({self.timestamp:%Y-%m-%d %H:%M})"