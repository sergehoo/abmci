"""Alliance Kids (INN-24) : profils enfants rattachés au compte d'un parent (jamais publics, aucune donnée
au-delà du prénom, de l'année de naissance et d'un avatar), contenus validés par tranche d'âge, contrôle
parental (code parent, durée quotidienne, plages horaires, types autorisés), journal d'activité pour le parent.
Aucune messagerie, aucun commentaire, aucune publicité, aucun lien sortant hors vidéo YouTube sans cookie."""
from django.conf import settings
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from quiz.livres import LIVRES

TRANCHES = [("3-5", "3 à 5 ans"), ("6-8", "6 à 8 ans"), ("9-12", "9 à 12 ans")]
TYPES = [("histoire", "Histoire biblique"), ("chant", "Chant"), ("video", "Vidéo"), ("jeu", "Jeu éducatif")]
AVATARS = ["lion", "agneau", "colombe", "poisson", "baleine", "chameau", "etoile", "arc-en-ciel"]


def tranche_pour(annee):
    age = timezone.localdate().year - annee
    return "3-5" if age <= 5 else "6-8" if age <= 8 else "9-12"


class EspaceParent(models.Model):
    """Code parent (haché) : requis pour quitter le mode enfant et modifier les réglages."""
    parent = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="espace_kids")
    code_hash = models.CharField(max_length=128, blank=True, default="")
    echecs = models.PositiveSmallIntegerField(default=0)
    bloque_jusqu_a = models.DateTimeField(null=True, blank=True)


class Enfant(models.Model):
    parent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enfants_kids")
    prenom = models.CharField(max_length=40)
    annee_naissance = models.PositiveSmallIntegerField(validators=[MinValueValidator(2008), MaxValueValidator(2100)])
    avatar = models.CharField(max_length=20, choices=[(a, a) for a in AVATARS], default="agneau")
    minutes_par_jour = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(5), MaxValueValidator(240)])
    heure_debut = models.TimeField(null=True, blank=True, help_text="Plage autorisée (facultative)")
    heure_fin = models.TimeField(null=True, blank=True)
    types_autorises = models.JSONField(default=list, help_text="Vide : tous les types")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    @property
    def tranche(self):
        return tranche_pour(self.annee_naissance)


class Contenu(models.Model):
    class Statut(models.TextChoices):
        PROPOSE = "propose", "À valider"
        VALIDE = "valide", "Validé"
        RETIRE = "retire", "Retiré"

    class Jeu(models.TextChoices):
        QUIZ = "quiz", "Quiz junior (questions « Enfants » validées)"
        VERSET = "verset", "Verset à remettre dans l'ordre"

    titre = models.CharField(max_length=160)
    type = models.CharField(max_length=10, choices=TYPES)
    tranches = models.JSONField(default=list, help_text="Tranches d'âge visées")
    resume = models.CharField(max_length=300, blank=True, default="")
    texte = models.TextField(blank=True, default="", help_text="Histoire, paroles du chant ou verset du jeu")
    youtube_id = models.CharField(max_length=11, blank=True, default="")
    fichier = models.FileField(upload_to="kids/audio/", null=True, blank=True, validators=[FileExtensionValidator(["mp3", "m4a", "aac", "ogg"])])
    image = models.ImageField(upload_to="kids/images/", null=True, blank=True)
    jeu = models.CharField(max_length=8, choices=Jeu.choices, blank=True, default="")
    livre = models.CharField(max_length=40, blank=True, default="", choices=[("", "—")] + [(x, x) for x in LIVRES])
    chapitre = models.PositiveSmallIntegerField(null=True, blank=True)
    verset_debut = models.PositiveSmallIntegerField(null=True, blank=True)
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    duree_minutes = models.PositiveSmallIntegerField(default=5)
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.PROPOSE, db_index=True)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def reference(self):
        if not self.livre or not self.chapitre:
            return ""
        ref = f"{self.livre} {self.chapitre}"
        if self.verset_debut:
            ref += f":{self.verset_debut}" + (f"-{self.verset_fin}" if self.verset_fin and self.verset_fin != self.verset_debut else "")
        return ref


class Activite(models.Model):
    enfant = models.ForeignKey(Enfant, on_delete=models.CASCADE, related_name="activites")
    contenu = models.ForeignKey(Contenu, on_delete=models.SET_NULL, null=True, blank=True, related_name="activites")
    type = models.CharField(max_length=10, choices=TYPES)
    duree_secondes = models.PositiveIntegerField(default=0)
    score = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
