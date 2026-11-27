"""Intelligence artificielle (lot 09) : assistant spirituel (INN-05), copilote administratif (INN-30),
prédications intelligentes (INN-06), traduction (INN-08) et journal de consommation.

Les contenus produits par l'IA sont identifiés comme tels ; ceux destinés au public ne sont publiés qu'après
validation humaine. Les conversations de l'assistant sont privées (visibles du seul membre, supprimables,
purgées après la durée de conservation) ; le journal de consommation ne contient aucun contenu."""
from django.conf import settings
from django.db import models


class Conversation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations_ia")
    titre = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "Membre"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=9, choices=Role.choices)
    texte = models.TextField()
    citations = models.JSONField(default=list, blank=True, help_text="Passages bibliques et enseignements cités")
    orientation = models.BooleanField(default=False, help_text="Invitation à rencontrer un pasteur")
    urgence = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class Utilisation(models.Model):
    """Consommation (jetons) par fonction, sans aucun contenu."""

    class Statut(models.TextChoices):
        OK = "ok", "Réussi"
        REFUS = "refus", "Refusé par le modèle"
        ERREUR = "erreur", "Erreur"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    fonction = models.CharField(max_length=20, db_index=True)
    modele = models.CharField(max_length=60, blank=True, default="")
    tokens_entree = models.PositiveIntegerField(default=0)
    tokens_sortie = models.PositiveIntegerField(default=0)
    tokens_cache_lus = models.PositiveIntegerField(default=0)
    tokens_cache_ecrits = models.PositiveIntegerField(default=0)
    statut = models.CharField(max_length=6, choices=Statut.choices, default=Statut.OK)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class AnalysePredication(models.Model):
    """Prédication intelligente (INN-06) : transcription importée (texte, VTT ou SRT), puis résumé, chapitres,
    versets cités et fiche de méditation produits par l'IA, publiés seulement après relecture humaine."""

    class Statut(models.TextChoices):
        TRANSCRIPTION = "transcription", "Transcription importée"
        TRANSCRIRE = "transcrire", "Transcription automatique en cours"
        EN_COURS = "en_cours", "Analyse en cours"
        A_VALIDER = "a_valider", "À relire"
        PUBLIEE = "publiee", "Publiée"
        ERREUR = "erreur", "Erreur"

    media = models.OneToOneField("mediatheque.Media", on_delete=models.CASCADE, related_name="analyse_ia")
    source = models.CharField(max_length=5, default="texte", help_text="texte, vtt, srt ou audio (transcription automatique)")
    transcription = models.TextField()
    segments = models.JSONField(default=list, blank=True, help_text="Sous-titres d'origine : [{debut, fin, texte}]")
    resume = models.TextField(blank=True, default="")
    chapitres = models.JSONField(default=list, blank=True)
    versets = models.JSONField(default=list, blank=True)
    fiche = models.JSONField(default=dict, blank=True, help_text="Fiche de méditation")
    mots_cles = models.JSONField(default=list, blank=True)
    statut = models.CharField(max_length=13, choices=Statut.choices, default=Statut.TRANSCRIPTION, db_index=True)
    erreur = models.CharField(max_length=300, blank=True, default="")
    genere_le = models.DateTimeField(null=True, blank=True)
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


LANGUES = [("en", "Anglais"), ("dyu", "Dioula (expérimental)"), ("bci", "Baoulé (expérimental)")]


class Traduction(models.Model):
    """Traduction (INN-08) des sous-titres, du résumé et de la fiche ; validation humaine avant publication."""

    class Statut(models.TextChoices):
        EN_COURS = "en_cours", "Traduction en cours"
        A_VALIDER = "a_valider", "À relire"
        PUBLIEE = "publiee", "Publiée"
        ERREUR = "erreur", "Erreur"

    analyse = models.ForeignKey(AnalysePredication, on_delete=models.CASCADE, related_name="traductions")
    langue = models.CharField(max_length=3, choices=LANGUES)
    sous_titres = models.JSONField(default=list, blank=True)
    resume = models.TextField(blank=True, default="")
    fiche = models.JSONField(default=dict, blank=True)
    statut = models.CharField(max_length=9, choices=Statut.choices, default=Statut.EN_COURS)
    erreur = models.CharField(max_length=300, blank=True, default="")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["analyse", "langue"], name="traduction_unique")]


class ConfigurationIA(models.Model):
    """Paramètres d'exploitation de l'IA (une seule ligne, pk=1), modifiables dans la console (`ia.manage`).
    Les valeurs vides reprennent celles de l'environnement (IA_MODELE, IA_QUOTAS, IA_BUDGET_MENSUEL_USD, IA_URGENCES).
    `fonctions` : {code: {"active": bool, "modele": str, "effort": str, "quota": int}} pour assistant, copilote,
    predication, traduction et transcription. Aucun secret n'est stocké ici."""
    budget_mensuel_usd = models.DecimalField("plafond mensuel (USD)", max_digits=9, decimal_places=2, null=True, blank=True)
    numeros_urgence = models.CharField(max_length=300, blank=True, default="")
    fonctions = models.JSONField(default=dict, blank=True)
    modifie_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuration de l'IA"
