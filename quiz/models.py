"""Quiz bibliques (INN-23) : banque de questions administrable (proposée → validée), références bibliques,
niveaux et thèmes, quiz quotidien, challenges, corrections et badges."""
from django.conf import settings
from django.db import models

from .livres import LIVRES

NIVEAUX = [("enfant", "Enfants"), ("decouverte", "Découverte"), ("intermediaire", "Intermédiaire"), ("avance", "Avancé")]


class Question(models.Model):
    class Statut(models.TextChoices):
        PROPOSEE = "proposee", "À valider"
        VALIDEE = "validee", "Validée"
        RETIREE = "retiree", "Retirée"

    texte = models.CharField(max_length=400)
    choix = models.JSONField(default=list, help_text="2 à 4 propositions")
    bonne_reponse = models.PositiveSmallIntegerField(help_text="Indice de la bonne proposition")
    explication = models.TextField(blank=True, default="")
    livre = models.CharField(max_length=40, choices=[(x, x) for x in LIVRES])
    chapitre = models.PositiveSmallIntegerField()
    verset_debut = models.PositiveSmallIntegerField(null=True, blank=True)
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    niveau = models.CharField(max_length=14, choices=NIVEAUX, default="decouverte", db_index=True)
    theme = models.CharField(max_length=60, blank=True, default="")
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.PROPOSEE, db_index=True)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    derniere_utilisation = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def reference(self):
        ref = f"{self.livre} {self.chapitre}"
        if self.verset_debut:
            ref += f":{self.verset_debut}" + (f"-{self.verset_fin}" if self.verset_fin and self.verset_fin != self.verset_debut else "")
        return ref


class QuizQuotidien(models.Model):
    date = models.DateField(unique=True)
    questions = models.ManyToManyField(Question, related_name="quiz_quotidiens")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]


class Challenge(models.Model):
    titre = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    niveau = models.CharField(max_length=14, choices=NIVEAUX, default="decouverte")
    debut = models.DateTimeField()
    fin = models.DateTimeField()
    questions = models.ManyToManyField(Question, related_name="challenges")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True, related_name="challenges",
                               help_text="Vide : challenge national")
    publie = models.BooleanField(default=False)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-debut"]


class Participation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="participations_quiz")
    quotidien = models.ForeignKey(QuizQuotidien, on_delete=models.CASCADE, null=True, blank=True, related_name="participations")
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE, null=True, blank=True, related_name="participations")
    bonnes = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField(default=0)
    duree_secondes = models.PositiveIntegerField(null=True, blank=True)
    reponses = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "quotidien"], name="participation_quotidien_unique"),
            models.UniqueConstraint(fields=["user", "challenge"], name="participation_challenge_unique"),
        ]


class Badge(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    nom = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    icone = models.CharField(max_length=40, default="award")
    ordre = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["ordre"]


class BadgeObtenu(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="badges_quiz")
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="obtentions")
    obtenu_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "badge"], name="badge_unique")]
