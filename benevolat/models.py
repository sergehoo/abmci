"""Bénévolat (INN-20) : missions, engagements, profil (compétences, disponibilités), mobilisation, suivi."""
from django.conf import settings
from django.db import models


class Mission(models.Model):
    class Type(models.TextChoices):
        ACCUEIL = "accueil", "Accueil"
        VISITE = "visite", "Visites (malades, personnes isolées)"
        DON_SANG = "don_sang", "Don de sang"
        LOGISTIQUE = "logistique", "Logistique"
        ENSEIGNEMENT = "enseignement", "Enseignement, soutien scolaire"
        SOLIDARITE = "solidarite", "Distribution solidaire"
        TECHNIQUE = "technique", "Son, image, numérique"
        AUTRE = "autre", "Autre"

    titre = models.CharField(max_length=160)
    type = models.CharField(max_length=14, choices=Type.choices, default=Type.AUTRE)
    description = models.TextField(blank=True, default="")
    competences = models.CharField("compétences souhaitées", max_length=300, blank=True, default="")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True, related_name="missions")
    lieu = models.CharField(max_length=200, blank=True, default="")
    debut = models.DateTimeField(db_index=True)
    fin = models.DateTimeField()
    places = models.PositiveSmallIntegerField(default=5)
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="missions_encadrees")
    publiee = models.BooleanField(default=False)
    annulee = models.BooleanField(default=False)
    derniere_mobilisation = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["debut"]

    def __str__(self):
        return self.titre


class Engagement(models.Model):
    class Statut(models.TextChoices):
        INSCRIT = "inscrit", "Inscrit"
        CONFIRME = "confirme", "Confirmé"
        PRESENT = "present", "Présent"
        ABSENT = "absent", "Absent"
        ANNULE = "annule", "Désisté"

    ACTIFS = (Statut.INSCRIT, Statut.CONFIRME, Statut.PRESENT)

    mission = models.ForeignKey(Mission, on_delete=models.CASCADE, related_name="engagements")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="engagements_benevoles")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.INSCRIT)
    message = models.CharField(max_length=300, blank=True, default="")
    rappel_envoye = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["mission", "user"], name="engagement_unique")]


class ProfilBenevole(models.Model):
    JOURS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profil_benevole")
    competences = models.CharField(max_length=300, blank=True, default="")
    disponibilites = models.JSONField(default=list, help_text="Jours : lun, mar, mer, jeu, ven, sam, dim")
    creneaux = models.CharField("créneaux préférés", max_length=200, blank=True, default="")
    accepte_sollicitations = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)
