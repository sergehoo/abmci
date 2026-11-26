"""RBAC de l'administration : rôle (ensemble de permissions « module.action ») attribué à un
utilisateur sur une assemblée (Eglise) ou au niveau national ; feature flags pilotés côté serveur."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from simple_history.models import HistoricalRecords

from .catalogue import PERMISSIONS


class AccessRole(models.Model):
    class Portee(models.TextChoices):
        NATIONAL = "national", "Nationale (toutes les assemblées)"
        ASSEMBLEE = "assemblee", "Par assemblée"

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField("nom", max_length=100)
    description = models.TextField(blank=True, default="")
    portee = models.CharField(max_length=10, choices=Portee.choices, default=Portee.ASSEMBLEE)
    permissions = models.JSONField(default=list, blank=True, help_text="Codes « module.action » (rbac.catalogue)")
    is_active = models.BooleanField("actif", default=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "rôle d'administration"
        verbose_name_plural = "rôles d'administration"
        ordering = ("name",)

    def __str__(self):
        return self.name

    def clean(self):
        inconnues = sorted(set(self.permissions or []) - PERMISSIONS)
        if inconnues:
            raise ValidationError({"permissions": f"Permissions inconnues : {', '.join(inconnues)}"})


class RoleAssignment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(AccessRole, on_delete=models.PROTECT, related_name="assignments")
    # Vide = portée nationale (réservé aux rôles de portée nationale)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="role_assignments", verbose_name="assemblée")
    is_active = models.BooleanField("actif", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    history = HistoricalRecords()

    class Meta:
        verbose_name = "attribution de rôle"
        verbose_name_plural = "attributions de rôles"
        constraints = [
            models.UniqueConstraint(fields=["user", "role", "eglise"], name="rbac_attribution_unique"),
            models.UniqueConstraint(fields=["user", "role"], condition=models.Q(eglise__isnull=True),
                                    name="rbac_attribution_nationale_unique"),
        ]

    def __str__(self):
        return f"{self.user} — {self.role} ({self.eglise or 'national'})"

    def clean(self):
        if not self.role_id:
            return
        if self.role.portee == AccessRole.Portee.NATIONAL and self.eglise_id:
            raise ValidationError({"eglise": "Ce rôle est national : laisser l'assemblée vide."})
        if self.role.portee == AccessRole.Portee.ASSEMBLEE and not self.eglise_id:
            raise ValidationError({"eglise": "Ce rôle s'exerce sur une assemblée : la préciser."})


class FeatureFlag(models.Model):
    """Activation d'un module : globale, ou limitée à certaines assemblées. Ne remplace pas les permissions."""
    code = models.SlugField(max_length=60, unique=True)
    label = models.CharField("libellé", max_length=120)
    description = models.TextField(blank=True, default="")
    enabled = models.BooleanField("activé", default=False)
    eglises = models.ManyToManyField("fidele.Eglise", blank=True, related_name="feature_flags",
                                     verbose_name="limité aux assemblées",
                                     help_text="Vide : s'applique à toutes les assemblées.")
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords(m2m_fields=[eglises])

    class Meta:
        verbose_name = "fonctionnalité (feature flag)"
        verbose_name_plural = "fonctionnalités (feature flags)"
        ordering = ("code",)

    def __str__(self):
        return f"{self.code} ({'activé' if self.enabled else 'désactivé'})"


class ParametresMobile(models.Model):
    """Paramétrage distant de l'application mobile (cahier MOB-17, MOB-18) : une seule ligne.

    Les versions sont des numéros de build (versionCode Android / CFBundleVersion iOS)."""
    build_minimum_android = models.PositiveIntegerField("build minimum Android", default=0,
                                                        help_text="En dessous : mise à jour obligatoire.")
    build_recommande_android = models.PositiveIntegerField("build recommandé Android", default=0,
                                                           help_text="En dessous : mise à jour proposée.")
    build_minimum_ios = models.PositiveIntegerField("build minimum iOS", default=0)
    build_recommande_ios = models.PositiveIntegerField("build recommandé iOS", default=0)
    url_android = models.URLField("lien Play Store", blank=True,
                                  default="https://play.google.com/store/apps/details?id=com.allianceconnect.app")
    url_ios = models.URLField("lien App Store", blank=True, default="")
    maintenance = models.BooleanField(default=False, help_text="Affiche un écran de maintenance à l'ouverture.")
    message_maintenance = models.CharField(max_length=300, blank=True, default="")
    message_mise_a_jour = models.CharField(max_length=300, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "paramètres de l'application mobile"
        verbose_name_plural = "paramètres de l'application mobile"

    def __str__(self):
        return "Paramètres de l'application mobile"

    def clean(self):
        for plateforme in ("android", "ios"):
            if getattr(self, f"build_minimum_{plateforme}") > getattr(self, f"build_recommande_{plateforme}") > 0:
                raise ValidationError({f"build_recommande_{plateforme}": "Le build recommandé doit être ≥ au minimum."})

    @classmethod
    def courant(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
