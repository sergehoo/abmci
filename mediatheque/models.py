"""Médiathèque (INN-13, INN-28) : prédications, enseignements, podcasts et documents éditorialisés.

Une vidéo est une vidéo YouTube (identifiant validé, lecteur sans cookie) ; un audio ou un document est un
fichier déposé (formats et tailles bornés) ; le téléchargement n'est proposé que s'il est autorisé."""
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, RegexValidator
from django.db import models
from django.utils.text import slugify
from simple_history.models import HistoricalRecords

ID_YOUTUBE = re.compile(r"^[A-Za-z0-9_-]{11}$")
AUDIO_MAX = 150 * 1024 * 1024
DOCUMENT_MAX = 25 * 1024 * 1024


def slug_unique(modele, base, pk=None):
    racine = slugify(base)[:70] or "contenu"
    slug, i = racine, 2
    while modele.objects.filter(slug=slug).exclude(pk=pk).exists():
        slug, i = f"{racine}-{i}", i + 1
    return slug


class Serie(models.Model):
    titre = models.CharField(max_length=160)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    description = models.TextField(blank=True, default="")
    image = models.ImageField(upload_to="mediatheque/series/", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["titre"]
        verbose_name = "série"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slug_unique(Serie, self.titre, self.pk)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titre


def taille_max(maximum):
    def valider(fichier):
        if fichier and fichier.size > maximum:
            raise ValidationError(f"Fichier trop volumineux ({maximum // (1024 * 1024)} Mo au plus).")
    return valider


class Media(models.Model):
    class Type(models.TextChoices):
        VIDEO = "video", "Vidéo"
        AUDIO = "audio", "Audio / podcast"
        DOCUMENT = "document", "Document"

    type = models.CharField(max_length=10, choices=Type.choices, default=Type.VIDEO)
    titre = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    orateur = models.CharField(max_length=120, blank=True, default="")
    date = models.DateField(null=True, blank=True)
    serie = models.ForeignKey(Serie, on_delete=models.SET_NULL, null=True, blank=True, related_name="medias")
    description = models.TextField(blank=True, default="")
    references = models.CharField("références bibliques", max_length=300, blank=True, default="",
                                  help_text="ex. Jean 3:16 ; Romains 8:28")
    youtube_id = models.CharField(max_length=11, blank=True, default="", db_index=True,
                                  validators=[RegexValidator(ID_YOUTUBE, "Identifiant YouTube invalide.")])
    fichier = models.FileField(upload_to="mediatheque/fichiers/", null=True, blank=True,
                               validators=[FileExtensionValidator(["mp3", "m4a", "aac", "ogg", "pdf"])])
    duree_secondes = models.PositiveIntegerField(null=True, blank=True)
    telechargeable = models.BooleanField("téléchargement autorisé", default=False)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="medias", help_text="Vide : contenu national")
    publie = models.BooleanField("publié", default=False, db_index=True)
    publie_le = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-date", "-created_at"]
        verbose_name = "contenu de la médiathèque"
        verbose_name_plural = "contenus de la médiathèque"
        indexes = [models.Index(fields=["publie", "type", "-date"])]

    def clean(self):
        if self.type == self.Type.VIDEO and not self.youtube_id:
            raise ValidationError({"youtube_id": "Indiquez la vidéo YouTube."})
        if self.type in (self.Type.AUDIO, self.Type.DOCUMENT) and not self.fichier:
            raise ValidationError({"fichier": "Déposez le fichier."})
        if self.fichier:
            ext = self.fichier.name.rsplit(".", 1)[-1].lower()
            attendu = {"pdf"} if self.type == self.Type.DOCUMENT else {"mp3", "m4a", "aac", "ogg"}
            if self.type != self.Type.VIDEO and ext not in attendu:
                raise ValidationError({"fichier": "Format de fichier inattendu pour ce type de contenu."})
            maximum = DOCUMENT_MAX if self.type == self.Type.DOCUMENT else AUDIO_MAX
            taille_max(maximum)(self.fichier)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slug_unique(Media, self.titre, self.pk)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titre
