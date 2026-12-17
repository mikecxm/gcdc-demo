from rest_framework.permissions import BasePermission

from apps.users.models import RoleName


class IsScientificCommittee(BasePermission):
    """
    HU-16 (GCDC-21): Permite el acceso únicamente a usuarios autenticados
    con rol de Miembro del Comité Científico (COMITE).
    """

    message = "No tienes permiso para generar la agenda. Se requiere rol COMITE."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.has_role(RoleName.COMITE)
        )


class IsCommitteeOrAdmin(BasePermission):
    """
    HU-17 (GCDC-181): Permite el acceso únicamente a usuarios autenticados
    con rol COMITE o ADMIN.
    """

    message = "No tienes permiso para modificar o publicar la agenda. Se requiere rol COMITE o ADMIN."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (
                request.user.has_role(RoleName.COMITE)
                or request.user.has_role(RoleName.ADMIN)
            )
        )
