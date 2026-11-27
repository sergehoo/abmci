"""Alliance Academy (INN-22) : version en ligne des parcours du catalogue `formation`.

Un parcours existant (`formation.Formation`) devient un cours en ligne : chapitres, ressources (texte, vidéo
YouTube, audio, PDF), évaluations, inscriptions individuelles, progression et certificat PDF vérifiable par QR.
Les tables du module formation (sessions, présences) ne sont pas modifiées."""
from django.conf import settings
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models


class Cours(models.Model):
    class Niveau(models.TextChoices):
        DEBUTANT = "debutant", "Débutant"
        INTERMEDIAIRE = "intermediaire", "Intermédiaire"
        AVANCE = "avance", "Avancé"

    formation = models.OneToOneField("formation.Formation", on_delete=models.CASCADE, related_name="cours_en_ligne")
    resume = models.CharField(max_length=300, blank=True, default="")
    image = models.ImageField(upload_to="academy/cours/", null=True, blank=True)
    niveau = models.CharField(max_length=14, choices=Niveau.choices, default=Niveau.DEBUTANT)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.SET_NULL, null=True, blank=True, related_name="cours",
                               help_text="Assemblée responsable ; vide : national")
    formateurs = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="cours_animes")
    ouvert_a_tous = models.BooleanField("ouvert aux non-fidèles", default=True)
    publie = models.BooleanField(default=False)
    seuil_reussite = models.PositiveSmallIntegerField(default=70, validators=[MinValueValidator(1), MaxValueValidator(100)],
                                                      help_text="Score minimal (%) à chaque évaluation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.formation.nom


class Chapitre(models.Model):
    cours = models.ForeignKey(Cours, on_delete=models.CASCADE, related_name="chapitres")
    ordre = models.PositiveSmallIntegerField(default=1)
    titre = models.CharField(max_length=200)
    resume = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["ordre", "pk"]


class Ressource(models.Model):
    class Type(models.TextChoices):
        TEXTE = "texte", "Texte"
        VIDEO = "video", "Vidéo"
        AUDIO = "audio", "Audio"
        PDF = "pdf", "Document PDF"

    chapitre = models.ForeignKey(Chapitre, on_delete=models.CASCADE, related_name="ressources")
    ordre = models.PositiveSmallIntegerField(default=1)
    type = models.CharField(max_length=6, choices=Type.choices, default=Type.TEXTE)
    titre = models.CharField(max_length=200)
    contenu = models.TextField(blank=True, default="")
    youtube_id = models.CharField(max_length=11, blank=True, default="")
    fichier = models.FileField(upload_to="academy/ressources/", null=True, blank=True,
                               validators=[FileExtensionValidator(["pdf", "mp3", "m4a", "aac", "ogg"])])
    duree_minutes = models.PositiveSmallIntegerField(default=5)

    class Meta:
        ordering = ["ordre", "pk"]


class Evaluation(models.Model):
    cours = models.ForeignKey(Cours, on_delete=models.CASCADE, related_name="evaluations")
    chapitre = models.ForeignKey(Chapitre, on_delete=models.CASCADE, null=True, blank=True, related_name="evaluations",
                                 help_text="Vide : évaluation finale du cours")
    titre = models.CharField(max_length=200)
    consigne = models.TextField(blank=True, default="")
    tentatives_max = models.PositiveSmallIntegerField(default=3, validators=[MinValueValidator(1), MaxValueValidator(10)])
    ordre = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["ordre", "pk"]


class QuestionEvaluation(models.Model):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="questions")
    ordre = models.PositiveSmallIntegerField(default=1)
    texte = models.CharField(max_length=500)
    choix = models.JSONField(default=list, help_text="2 à 6 propositions")
    bonnes = models.JSONField(default=list, help_text="Indices des bonnes propositions")
    explication = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["ordre", "pk"]


class Inscription(models.Model):
    class Statut(models.TextChoices):
        ACTIVE = "active", "En cours"
        TERMINEE = "terminee", "Terminée"
        ABANDONNEE = "abandonnee", "Abandonnée"

    cours = models.ForeignKey(Cours, on_delete=models.CASCADE, related_name="inscriptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="inscriptions_academy")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    termine_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cours", "user"], name="inscription_academy_unique")]


class Progression(models.Model):
    inscription = models.ForeignKey(Inscription, on_delete=models.CASCADE, related_name="progressions")
    ressource = models.ForeignKey(Ressource, on_delete=models.CASCADE, related_name="progressions")
    terminee_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inscription", "ressource"], name="progression_unique")]


class Tentative(models.Model):
    inscription = models.ForeignKey(Inscription, on_delete=models.CASCADE, related_name="tentatives")
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="tentatives")
    score = models.PositiveSmallIntegerField()
    reussie = models.BooleanField(default=False)
    reponses = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Certificat(models.Model):
    inscription = models.OneToOneField(Inscription, on_delete=models.CASCADE, related_name="certificat")
    code = models.CharField(max_length=24, unique=True)
    note = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Moyenne des évaluations (%)")
    delivre_le = models.DateTimeField(auto_now_add=True)
    revoque = models.BooleanField(default=False)
