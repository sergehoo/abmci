"""Messagerie (cahier INN-03) : conversations privées (deux personnes) et collectives, pièces jointes,
messages vocaux, accusés de lecture, respect des blocages. Activée par le flag « messagerie »."""
from django.conf import settings
from django.db import models
from abmci.utils.fichiers import NomAleatoire

User = settings.AUTH_USER_MODEL


class Conversation(models.Model):
    class Type(models.TextChoices):
        PRIVEE = "privee", "Privée"
        GROUPE = "groupe", "Collective"

    type = models.CharField(max_length=10, choices=Type.choices, default=Type.PRIVEE)
    titre = models.CharField(max_length=120, blank=True, default="")
    # Clé unique d'une conversation privée (« idmin-idmax ») : une seule conversation par paire
    cle_privee = models.CharField(max_length=40, unique=True, null=True, blank=True, editable=False)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    dernier_message_le = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ("-dernier_message_le", "-created_at")

    def __str__(self):
        return self.titre or f"Conversation {self.pk}"

    @staticmethod
    def cle_pour(a_id, b_id):
        return f"{min(a_id, b_id)}-{max(a_id, b_id)}"


class Participant(models.Model):
    class Role(models.TextChoices):
        MEMBRE = "membre", "Membre"
        ADMIN = "admin", "Administrateur"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="participants")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="participations")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBRE)
    dernier_lu = models.ForeignKey("Message", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    dernier_lu_le = models.DateTimeField(null=True, blank=True)
    muet = models.BooleanField(default=False)  # pas de notification push
    actif = models.BooleanField(default=True)  # False : a quitté la conversation (historique conservé)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("conversation", "user")]


class Message(models.Model):
    class Type(models.TextChoices):
        TEXTE = "texte", "Texte"
        IMAGE = "image", "Image"
        AUDIO = "audio", "Message vocal"
        FICHIER = "fichier", "Fichier"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    auteur = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="messages_envoyes")
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.TEXTE)
    texte = models.TextField(blank=True, default="", max_length=4000)
    fichier = models.FileField(upload_to=NomAleatoire("messagerie/%Y/%m/"), blank=True)
    nom_fichier = models.CharField(max_length=200, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    supprime = models.BooleanField(default=False)  # « message supprimé » : contenu effacé, trace conservée
    contenu = models.JSONField(null=True, blank=True)  # contenu partagé (référence structurée, carte recalculée)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [models.Index(fields=["conversation", "-id"])]
