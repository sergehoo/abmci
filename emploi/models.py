"""Alliance Emploi (INN-18) : offres (emploi, stage…), profils recruteurs et candidats, CV privés,
candidatures et suivi, favoris, alertes. Toute offre est modérée avant publication."""
from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from abmci.services.stockage_prive import stockage

CONTRATS = [("cdi", "CDI"), ("cdd", "CDD"), ("stage", "Stage"), ("alternance", "Alternance"),
            ("freelance", "Indépendant / mission"), ("interim", "Intérim"), ("benevolat", "Bénévolat")]


def chemin_cv(instance, nom):
    return f"cv/{instance.user_id if hasattr(instance, 'user_id') else instance.candidat_id}/{nom}"


class ProfilRecruteur(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profil_recruteur")
    organisation = models.CharField(max_length=160)
    entreprise = models.ForeignKey("business.Entreprise", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="recruteurs", help_text="Fiche de l'annuaire Alliance Business (facultatif)")
    secteur = models.CharField(max_length=120, blank=True, default="")
    description = models.TextField(blank=True, default="")
    email_contact = models.EmailField(blank=True, default="")
    telephone = models.CharField(max_length=30, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)


class ProfilCandidat(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profil_candidat")
    titre = models.CharField("métier recherché", max_length=160, blank=True, default="")
    resume = models.TextField(blank=True, default="")
    competences = models.ManyToManyField("fidele.Competence", blank=True, related_name="candidats")
    experience_annees = models.PositiveSmallIntegerField(default=0)
    localisation = models.CharField(max_length=120, blank=True, default="")
    cv = models.FileField(storage=stockage, upload_to=chemin_cv, null=True, blank=True,
                          validators=[FileExtensionValidator(["pdf"])])
    disponible = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)


class Offre(models.Model):
    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        MODERATION = "moderation", "En modération"
        PUBLIEE = "publiee", "Publiée"
        REFUSEE = "refusee", "Refusée"
        POURVUE = "pourvue", "Pourvue"
        CLOSE = "close", "Close"

    recruteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="offres_emploi")
    organisation = models.CharField(max_length=160)
    titre = models.CharField(max_length=160)
    metier = models.CharField(max_length=120, blank=True, default="")
    type_contrat = models.CharField(max_length=12, choices=CONTRATS)
    description = models.TextField()
    localisation = models.CharField(max_length=120)
    teletravail = models.BooleanField(default=False)
    experience_min = models.PositiveSmallIntegerField("expérience minimale (années)", default=0)
    remuneration = models.CharField(max_length=120, blank=True, default="")
    date_limite = models.DateField(null=True, blank=True)
    competences = models.ManyToManyField("fidele.Competence", blank=True, related_name="offres")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.SET_NULL, null=True, blank=True, related_name="offres",
                               help_text="Assemblée du recruteur (portée de modération) ; vide : national")
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.BROUILLON, db_index=True)
    motif_moderation = models.CharField(max_length=500, blank=True, default="")
    modere_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    publie_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-publie_le", "-created_at"]
        indexes = [models.Index(fields=["statut", "-publie_le"])]


class Candidature(models.Model):
    class Statut(models.TextChoices):
        ENVOYEE = "envoyee", "Envoyée"
        VUE = "vue", "Consultée"
        PRESELECTIONNEE = "preselectionnee", "Présélectionnée"
        ENTRETIEN = "entretien", "Entretien prévu"
        RETENUE = "retenue", "Retenue"
        NON_RETENUE = "non_retenue", "Non retenue"
        RETIREE = "retiree", "Retirée"

    offre = models.ForeignKey(Offre, on_delete=models.CASCADE, related_name="candidatures")
    candidat = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="candidatures_emploi")
    lettre = models.TextField(blank=True, default="")
    cv = models.FileField(storage=stockage, upload_to=chemin_cv, null=True, blank=True,
                          validators=[FileExtensionValidator(["pdf"])])
    statut = models.CharField(max_length=16, choices=Statut.choices, default=Statut.ENVOYEE)
    note_recruteur = models.CharField(max_length=500, blank=True, default="")
    message_candidat = models.CharField("message au candidat", max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["offre", "candidat"], name="candidature_unique")]


class OffreFavorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="offres_favorites")
    offre = models.ForeignKey(Offre, on_delete=models.CASCADE, related_name="favoris")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "offre"], name="offre_favorite_unique")]


class AlerteEmploi(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alertes_emploi")
    mots_cles = models.CharField(max_length=120, blank=True, default="")
    localisation = models.CharField(max_length=120, blank=True, default="")
    type_contrat = models.CharField(max_length=12, choices=CONTRATS, blank=True, default="")
    experience_max = models.PositiveSmallIntegerField(null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
