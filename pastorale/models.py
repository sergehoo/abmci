"""Rendez-vous pastoral (INN-10) : disponibilités des pasteurs, réservation par le membre, confirmation,
rappels, annulation ; entretien sur place, par téléphone ou en visio.

Confidentialité : le motif détaillé n'est lisible que du demandeur et des personnes ayant un accès pastoral
(`pastorale.view`) sur l'assemblée — jamais d'un rôle technique ni de l'administration Django."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Mode(models.TextChoices):
    SUR_PLACE = "sur_place", "Sur place"
    TELEPHONE = "telephone", "Par téléphone"
    VISIO = "visio", "En visio"


class Creneau(models.Model):
    """Disponibilité d'un pasteur (une place par créneau)."""
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, related_name="creneaux_pastoraux")
    pasteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="creneaux_pastoraux")
    debut = models.DateTimeField()
    fin = models.DateTimeField()
    modes = models.JSONField(default=list, help_text="Sous-ensemble de : sur_place, telephone, visio")
    lieu = models.CharField(max_length=200, blank=True, default="")
    actif = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["debut"]
        indexes = [models.Index(fields=["eglise", "debut"]), models.Index(fields=["pasteur", "debut"])]

    def clean(self):
        if self.debut and self.fin and self.fin <= self.debut:
            raise ValidationError({"fin": "La fin doit suivre le début."})
        if not self.modes or any(m not in Mode.values for m in self.modes):
            raise ValidationError({"modes": "Choisissez au moins un mode d'entretien."})

    def __str__(self):
        return f"{self.pasteur} — {timezone.localtime(self.debut):%d/%m/%Y %H:%M}"


class RendezVous(models.Model):
    class Statut(models.TextChoices):
        DEMANDE = "demande", "Demandé"
        CONFIRME = "confirme", "Confirmé"
        REFUSE = "refuse", "Décliné"
        ANNULE = "annule", "Annulé"
        HONORE = "honore", "Honoré"
        ABSENT = "absent", "Absence"

    class Motif(models.TextChoices):
        ECOUTE = "ecoute", "Besoin d'écoute"
        CONSEIL = "conseil", "Conseil spirituel"
        PRIERE = "priere", "Prière"
        FAMILLE = "famille", "Couple et famille"
        DEUIL = "deuil", "Deuil ou épreuve"
        SACREMENT = "sacrement", "Baptême, mariage, présentation"
        AUTRE = "autre", "Autre"

    ACTIFS = (Statut.DEMANDE, Statut.CONFIRME)

    demandeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rendez_vous")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, related_name="rendez_vous_pastoraux")
    creneau = models.ForeignKey(Creneau, on_delete=models.SET_NULL, null=True, blank=True, related_name="rendez_vous")
    pasteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="rendez_vous_pastoraux")
    debut = models.DateTimeField(null=True, blank=True, help_text="Vide tant qu'une demande libre n'est pas planifiée")
    fin = models.DateTimeField(null=True, blank=True)
    mode = models.CharField(max_length=12, choices=Mode.choices, default=Mode.SUR_PLACE)
    motif = models.CharField(max_length=12, choices=Motif.choices, default=Motif.ECOUTE)
    message = models.TextField("précisions (confidentiel)", blank=True, default="")
    telephone = models.CharField(max_length=30, blank=True, default="")
    lien_visio = models.URLField(blank=True, default="")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.DEMANDE, db_index=True)
    note_pasteur = models.CharField("message au demandeur", max_length=500, blank=True, default="")
    annule_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    rappel_veille = models.BooleanField(default=False)
    rappel_heure = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "rendez-vous pastoral"
        verbose_name_plural = "rendez-vous pastoraux"
        indexes = [models.Index(fields=["eglise", "statut", "debut"]), models.Index(fields=["demandeur", "-created_at"])]
        constraints = [
            # Une seule réservation active par créneau
            models.UniqueConstraint(fields=["creneau"], condition=models.Q(statut__in=["demande", "confirme"]),
                                    name="un_rdv_actif_par_creneau"),
        ]

    def __str__(self):
        return f"Rendez-vous #{self.pk} ({self.get_statut_display()})"
