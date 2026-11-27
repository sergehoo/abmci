"""Alliance Business (INN-19) : annuaire des entreprises, entrepreneurs, artisans et professionnels.

Les activités réutilisent le référentiel existant `fidele.Competence` (aucun doublon : une compétence est
retrouvée par son nom, sans tenir compte de la casse, avant d'être créée). Une fiche n'est publique qu'après
vérification administrative."""
from django.conf import settings
from django.contrib.gis.db import models as gis
from django.core.validators import FileExtensionValidator
from django.db import models
from django.utils.text import slugify


class Entreprise(models.Model):
    class Type(models.TextChoices):
        ENTREPRISE = "entreprise", "Entreprise"
        ENTREPRENEUR = "entrepreneur", "Entrepreneur"
        ARTISAN = "artisan", "Artisan"
        PROFESSIONNEL = "professionnel", "Profession libérale"
        ASSOCIATION = "association", "Association / ONG"

    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        VERIFICATION = "verification", "En vérification"
        VERIFIEE = "verifiee", "Vérifiée"
        REFUSEE = "refusee", "Refusée"
        SUSPENDUE = "suspendue", "Suspendue"

    proprietaire = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="entreprises")
    nom = models.CharField(max_length=160)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    type = models.CharField(max_length=14, choices=Type.choices, default=Type.ENTREPRISE)
    activites = models.ManyToManyField("fidele.Competence", blank=True, related_name="entreprises")
    description = models.TextField(blank=True, default="")
    telephone = models.CharField(max_length=30, blank=True, default="")
    whatsapp = models.CharField(max_length=30, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    site = models.URLField(blank=True, default="")
    adresse = models.CharField(max_length=250, blank=True, default="")
    ville = models.CharField(max_length=120, blank=True, default="")
    location = gis.PointField(srid=4326, null=True, blank=True)
    logo = models.ImageField(upload_to="business/logos/", null=True, blank=True)
    afficher_contacts = models.BooleanField(default=True, help_text="Téléphone, WhatsApp et e-mail visibles publiquement")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.SET_NULL, null=True, blank=True, related_name="entreprises")
    statut = models.CharField(max_length=13, choices=Statut.choices, default=Statut.BROUILLON, db_index=True)
    motif = models.CharField(max_length=500, blank=True, default="")
    verifie_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    verifie_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nom"]

    def save(self, *args, **kwargs):
        if not self.slug:
            racine, i = slugify(self.nom)[:70] or "entreprise", 2
            slug = racine
            while Entreprise.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, i = f"{racine}-{i}", i + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nom


class Photo(models.Model):
    entreprise = models.ForeignKey(Entreprise, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="business/photos/",
                              validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "pk"]


class Prestation(models.Model):
    """Catalogue de services de la fiche (propre à l'entreprise)."""
    entreprise = models.ForeignKey(Entreprise, on_delete=models.CASCADE, related_name="prestations")
    titre = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    prix_indicatif = models.CharField(max_length=80, blank=True, default="")
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "pk"]


class Favori(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="entreprises_favorites")
    entreprise = models.ForeignKey(Entreprise, on_delete=models.CASCADE, related_name="favoris")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "entreprise"], name="entreprise_favorite_unique")]


class MiseEnRelation(models.Model):
    class Statut(models.TextChoices):
        ENVOYEE = "envoyee", "Envoyée"
        LUE = "lue", "Lue"
        REPONDUE = "repondue", "Répondue"

    entreprise = models.ForeignKey(Entreprise, on_delete=models.CASCADE, related_name="demandes_contact")
    demandeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="demandes_contact")
    message = models.TextField()
    telephone = models.CharField(max_length=30, blank=True, default="")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ENVOYEE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
