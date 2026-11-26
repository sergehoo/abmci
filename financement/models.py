"""Financement participatif (INN-21) : campagnes avec objectif, dons Paystack, progression, justificatifs
d'utilisation des fonds, rapports. Aucun classement public des donateurs."""
from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.text import slugify


class Campagne(models.Model):
    titre = models.CharField(max_length=160)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    resume = models.CharField("résumé", max_length=300, blank=True, default="")
    description = models.TextField(blank=True, default="")
    objectif = models.PositiveIntegerField("objectif (montant)")
    devise = models.CharField(max_length=3, default="XOF")
    debut = models.DateField()
    fin = models.DateField(null=True, blank=True)
    image = models.ImageField(upload_to="financement/", null=True, blank=True)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="campagnes", help_text="Vide : campagne nationale")
    publiee = models.BooleanField(default=False)
    cloturee = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-debut", "-created_at"]

    def save(self, *args, **kwargs):
        if not self.slug:
            racine, i = slugify(self.titre)[:70] or "campagne", 2
            slug = racine
            while Campagne.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, i = f"{racine}-{i}", i + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titre


class Justificatif(models.Model):
    """Nouvelle de la campagne et preuve d'utilisation des fonds (transparence envers les donateurs)."""
    campagne = models.ForeignKey(Campagne, on_delete=models.CASCADE, related_name="justificatifs")
    titre = models.CharField(max_length=160)
    texte = models.TextField(blank=True, default="")
    montant_utilise = models.PositiveIntegerField(null=True, blank=True)
    fichier = models.FileField(upload_to="financement/justificatifs/", null=True, blank=True,
                               validators=[FileExtensionValidator(["pdf", "jpg", "jpeg", "png", "webp"])])
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
