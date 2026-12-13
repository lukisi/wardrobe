"""Permission helpers for costume managers, admins, and collaborators."""

from rest_framework.permissions import BasePermission, SAFE_METHODS

GESTISCE_COSTUMI_CODENAME = 'gestisce_costumi'
GESTISCE_COSTUMI_PERM = f'wardrobe.{GESTISCE_COSTUMI_CODENAME}'
GESTORI_COSTUMI_GROUP = 'Gestori costumi'

GESTISCE_UTENTI_CODENAME = 'gestisce_utenti'
GESTISCE_UTENTI_PERM = f'wardrobe.{GESTISCE_UTENTI_CODENAME}'
AMMINISTRATORI_GROUP = 'Amministratori'
COLLABORATORI_GROUP = 'Collaboratori'

ROLE_AMMINISTRATORE = 'amministratore'
ROLE_GESTORE_COSTUMI = 'gestore_costumi'
ROLE_COLLABORATORE = 'collaboratore'

ROLE_CHOICES = (
    (ROLE_AMMINISTRATORE, 'Amministratore'),
    (ROLE_GESTORE_COSTUMI, 'Gestore costumi'),
    (ROLE_COLLABORATORE, 'Collaboratore'),
)

ROLE_LABELS = dict(ROLE_CHOICES)

ROLE_GROUPS = {
    ROLE_AMMINISTRATORE: AMMINISTRATORI_GROUP,
    ROLE_GESTORE_COSTUMI: GESTORI_COSTUMI_GROUP,
    ROLE_COLLABORATORE: COLLABORATORI_GROUP,
}

ALL_ROLE_GROUP_NAMES = tuple(ROLE_GROUPS.values())


def user_can_manage_costumi(user) -> bool:
    """Staff/superuser or holders of gestisce_costumi (Gestori / Amministratori)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser or user.is_staff:
        return True
    return user.has_perm(GESTISCE_COSTUMI_PERM)


def user_can_manage_users(user) -> bool:
    """Staff/superuser or holders of gestisce_utenti (Amministratori)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser or user.is_staff:
        return True
    return user.has_perm(GESTISCE_UTENTI_PERM)


def get_user_role(user) -> str:
    """
    Resolve the single app role for display /api/me.

    Group membership wins; staff/superuser without a role group are treated as
    Amministratore (they already bypass permission checks).
    """
    if user is None or not getattr(user, 'is_authenticated', False):
        return ROLE_COLLABORATORE

    group_names = set(user.groups.values_list('name', flat=True))
    if AMMINISTRATORI_GROUP in group_names:
        return ROLE_AMMINISTRATORE
    if user.is_superuser or user.is_staff:
        return ROLE_AMMINISTRATORE
    if GESTORI_COSTUMI_GROUP in group_names:
        return ROLE_GESTORE_COSTUMI
    return ROLE_COLLABORATORE


def get_user_role_label(user) -> str:
    return ROLE_LABELS[get_user_role(user)]


def count_active_amministratori() -> int:
    """Active users in the Amministratori group (staff-only without group excluded)."""
    from django.contrib.auth import get_user_model

    User = get_user_model()
    return User.objects.filter(
        is_active=True,
        groups__name=AMMINISTRATORI_GROUP,
    ).distinct().count()


def set_user_role(user, role: str) -> None:
    """Assign exactly one role group; clears the other wardrobe role groups."""
    from django.contrib.auth.models import Group

    if role not in ROLE_GROUPS:
        raise ValueError(f'Ruolo non valido: {role}')

    role_groups = {
        name: Group.objects.get_or_create(name=name)[0]
        for name in ALL_ROLE_GROUP_NAMES
    }
    for group in role_groups.values():
        user.groups.remove(group)
    user.groups.add(role_groups[ROLE_GROUPS[role]])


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


class CanManageUsers(BasePermission):
    """Require gestisce_utenti (or staff/superuser)."""

    message = 'Non hai il permesso di gestire gli utenti.'

    def has_permission(self, request, view):
        return user_can_manage_users(request.user)
