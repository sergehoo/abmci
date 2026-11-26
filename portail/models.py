"""Portail communautaire web (cahier §10) : pages éditoriales publiques et invitations digitales (INN-27)."""
import secrets

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from simple_history.models import HistoricalRecords

slug_valide = RegexValidator(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", "Minuscules, chiffres et tirets uniquement.")


class PagePortail(models.Model):
    """Page « Découvrir » rédigée depuis l'administration (module Communication).

    Le contenu est du texte brut : paragraphes séparés par une ligne vide, intertitres préfixés par « ## ».
    Il est rendu en nœuds texte côté portail — jamais interprété comme du HTML."""
    slug = models.SlugField(max_length=80, unique=True, validators=[slug_valide])
    titre = models.CharField(max_length=160)
    resume = models.CharField("résumé", max_length=300, blank=True, default="")
    contenu = models.TextField(blank=True, default="")
    image = models.ImageField(upload_to="portail/", null=True, blank=True)
    publiee = models.BooleanField("publiée", default=False)
    ordre = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["ordre", "titre"]
        verbose_name = "page du portail"
        verbose_name_plural = "pages du portail"

    def __str__(self):
        return self.titre


def _jeton():
    return secrets.token_urlsafe(9)  # 12 caractères, non devinable


class Invitation(models.Model):
    """Lien d'invitation partageable (INN-27) : « X vous invite… », éventuellement à un événement public.
    Seul le prénom de l'invitant est affiché publiquement."""
    jeton = models.CharField(max_length=24, unique=True, default=_jeton, editable=False)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="invitations_portail")
    evenement = models.ForeignKey("event.Evenement", on_delete=models.CASCADE, null=True, blank=True,
                                  related_name="invitations_portail")
    message = models.CharField(max_length=280, blank=True, default="")
    vues = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["auteur", "-created_at"])]

    def __str__(self):
        return f"Invitation {self.jeton}"


chaine_youtube = RegexValidator(r"^UC[0-9A-Za-z_-]{22}$", "Identifiant de chaîne attendu (24 caractères commençant par « UC »).")


class ParametresPortail(models.Model):
    """Réglages éditoriaux du portail (singleton), modifiés par la Communication nationale depuis la console."""
    youtube_chaine = models.CharField("identifiant de chaîne YouTube", max_length=24, blank=True, default="",
                                      validators=[chaine_youtube],
                                      help_text="Prédications : dernières vidéos publiées par cette chaîne.")
    lien_youtube = models.URLField("page YouTube", blank=True, default="")
    lien_facebook = models.URLField("page Facebook", blank=True, default="")
    email_contact = models.EmailField("e-mail de contact", blank=True, default="")
    telephone_contact = models.CharField("téléphone de contact", max_length=40, blank=True, default="")
    adresse = models.CharField("adresse du siège", max_length=250, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "paramètres du portail"
        verbose_name_plural = "paramètres du portail"

    def __str__(self):
        return "Paramètres du portail"

    @classmethod
    def courant(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
