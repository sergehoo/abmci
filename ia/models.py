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
