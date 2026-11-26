"""Résolution des droits : permissions « module.action » × assemblées autorisées."""
from dataclasses import dataclass, field

from django.conf import settings
from rest_framework.permissions import BasePermission

from .catalogue import LEGACY_STAFF, PERMISSIONS, TECHNIQUE
from .models import AccessRole, FeatureFlag, RoleAssignment

NATIONAL = None  # portée « toutes les assemblées »


@dataclass(frozen=True)
class Grants:
    # code → None (toutes les assemblées) ou ensemble d'identifiants d'assemblées
    perms: dict = field(default_factory=dict)
    legacy: bool = False  # accès transitoire hérité de is_staff (aucun rôle attribué)

    @property
    def is_empty(self):
        return not self.perms

    def has(self, perm, eglise_id=None):
        """Sans assemblée : la permission existe sur au moins une portée."""
        if perm not in self.perms:
            return False
        scope = self.perms[perm]
        return eglise_id is None or scope is NATIONAL or eglise_id in scope

    def eglises_for(self, perm):
        """None = toutes ; ensemble vide = aucune."""
        return self.perms.get(perm, frozenset())

    def filter(self, queryset, perm, lookup="eglise"):
        """Restreint un queryset aux assemblées autorisées pour `perm` (via `lookup` → Eglise)."""
        scope = self.eglises_for(perm)
        if scope is NATIONAL:
            return queryset
        return queryset.filter(**{f"{lookup}__in": scope}) if scope else queryset.none()

    def is_national(self, perm):
        return perm in self.perms and self.perms[perm] is NATIONAL

    def as_dict(self):
        return {p: ("all" if s is NATIONAL else sorted(s)) for p, s in sorted(self.perms.items())}


def _union(current, eglise_id):
    if current is NATIONAL or eglise_id is NATIONAL:
        return NATIONAL
    return current | {eglise_id}


def resolve_grants(user):
    if not user or not user.is_authenticated or not user.is_active:
        return Grants()
    cached = getattr(user, "_rbac_grants", None)
    if cached is not None:
        return cached

    perms = {}
    assignments = (RoleAssignment.objects.filter(user=user, is_active=True, role__is_active=True)
                   .select_related("role"))
    has_assignment = False
    for a in assignments:
        national = a.role.portee == AccessRole.Portee.NATIONAL
        if not national and a.eglise_id is None:
            continue  # attribution incohérente (rôle d'assemblée sans assemblée) : ignorée
        has_assignment = True
        scope = NATIONAL if national else a.eglise_id
        for p in a.role.permissions or []:
            if p in PERMISSIONS:
                perms[p] = _union(perms.get(p, frozenset()), scope)

    legacy = False
    if (not has_assignment and (user.is_staff or user.is_superuser)
            and getattr(settings, "RBAC_LEGACY_STAFF_FALLBACK", True)):
        perms = {p: NATIONAL for p in LEGACY_STAFF}
        legacy = True
    if user.is_superuser:
        perms.update({p: NATIONAL for p in TECHNIQUE})

    grants = Grants(perms=perms, legacy=legacy)
    user._rbac_grants = grants
    return grants


def flags_for(user, grants=None):
    """Feature flags effectifs pour l'utilisateur (portée : assemblées administrées + la sienne)."""
    grants = grants or resolve_grants(user)
    national = any(s is NATIONAL for s in grants.perms.values())
    eglises = set()
    for s in grants.perms.values():
        if s is not NATIONAL:
            eglises |= s
    fidele = getattr(user, "fidele", None) if user and user.is_authenticated else None
    if getattr(fidele, "eglise_id", None):
        eglises.add(fidele.eglise_id)

    result = {}
    for flag in FeatureFlag.objects.prefetch_related("eglises"):
        cibles = {e.pk for e in flag.eglises.all()}
        result[flag.code] = bool(flag.enabled and (not cibles or national or cibles & eglises))
    return result


class ConsolePermission(BasePermission):
    """Vue de l'administration : `required_permission` (« module.action ») sur au moins une portée,
    ou, à défaut, un accès quelconque à l'administration. Expose les droits dans `request.grants`."""

    message = "Accès réservé aux administrateurs autorisés."

    def has_permission(self, request, view):
        grants = resolve_grants(request.user)
        request.grants = grants
        required = getattr(view, "required_permission", None)
        return grants.has(required) if required else not grants.is_empty


def utilisateurs_avec(permission, eglise_id):
    """Utilisateurs actifs disposant de `permission` sur l'assemblée (attribution locale ou nationale)."""
    from django.db.models import Q
    ids = set()
    for a in (RoleAssignment.objects.filter(is_active=True, user__is_active=True)
              .filter(Q(eglise_id=eglise_id) | Q(eglise__isnull=True)).select_related("role")):
        if permission in (a.role.permissions or []):  # permissions déjà développées (« module.action »)
            ids.add(a.user_id)
    return ids
