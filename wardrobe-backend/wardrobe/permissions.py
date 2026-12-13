"""Permission helpers for costume managers vs read-only authenticated users."""

from rest_framework.permissions import BasePermission, SAFE_METHODS

GESTISCE_COSTUMI_CODENAME = 'gestisce_costumi'
GESTISCE_COSTUMI_PERM = f'wardrobe.{GESTISCE_COSTUMI_CODENAME}'
GESTORI_COSTUMI_GROUP = 'Gestori costumi'


def user_can_manage_costumi(user) -> bool:
    """Staff/superuser or holders of gestisce_costumi (typically via Gestori costumi)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser or user.is_staff:
        return True
    return user.has_perm(GESTISCE_COSTUMI_PERM)


class IsAuthenticatedOrReadOnlyAuthenticated(BasePermission):
    """All authenticated users may read; writes require gestisce_costumi (or staff)."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return user_can_manage_costumi(request.user)


class CanManageCostumi(BasePermission):
    """Require gestisce_costumi (or staff/superuser)."""

    message = 'Non hai il permesso di gestire costumi, categorie o prenotazioni.'

    def has_permission(self, request, view):
        return user_can_manage_costumi(request.user)
