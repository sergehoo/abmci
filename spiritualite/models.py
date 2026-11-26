"""Vie spirituelle (lot 06, vague 2).

- Parcours spirituel (INN-07) : plans de lecture biblique, inscription, rappel quotidien, suivi **privé**.
- Journal spirituel (INN-11) : notes personnelles **strictement privées** (ni console, ni administration
  Django, ni historique) ; export par leur seul auteur.
- Salons de prière (INN-12) : rencontres d'intercession programmées (salon audio externe), modérateurs,
  inscription et rappel ; le lien n'est communiqué qu'aux inscrits, peu avant le début."""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.text import slugify


class PlanLecture(models.Model):
    titre = models.CharField(max_length=160)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    description = models.TextField(blank=True, default="")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="plans_lecture", help_text="Vide : plan national")
    version = models.CharField("version biblique", max_length=16, default="LSG")
    publie = models.BooleanField("publié", default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["titre"]
        verbose_name = "plan de lecture"

    def save(self, *args, **kwargs):
        if not self.slug:
            racine, i = slugify(self.titre)[:70] or "plan", 2
            slug = racine
            while PlanLecture.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, i = f"{racine}-{i}", i + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titre


def libelle_lectures(lectures):
    """[{livre: Genèse, debut: 1, fin: 2}] → « Genèse 1-2 »."""
    parties = []
    for l in lectures or []:
        debut, fin = l.get("debut"), l.get("fin") or l.get("debut")
        parties.append(f"{l.get('livre')} {debut}" + (f"-{fin}" if fin and fin != debut else ""))
    return " ; ".join(parties)


class JourPlan(models.Model):
    plan = models.ForeignKey(PlanLecture, on_delete=models.CASCADE, related_name="jours")
    numero = models.PositiveSmallIntegerField()
    lectures = models.JSONField(default=list, help_text="[{livre, debut, fin}] — chapitres")
    meditation = models.TextField("méditation", blank=True, default="")

    class Meta:
        ordering = ["numero"]
        constraints = [models.UniqueConstraint(fields=["plan", "numero"], name="jour_unique_par_plan")]

    @property
    def libelle(self):
        return libelle_lectures(self.lectures)


class InscriptionPlan(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="plans_lecture")
    plan = models.ForeignKey(PlanLecture, on_delete=models.CASCADE, related_name="inscriptions")
    debut = models.DateField()
    heure_rappel = models.TimeField(null=True, blank=True)
    dernier_rappel = models.DateField(null=True, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "plan"], name="une_inscription_par_plan")]


class JourLu(models.Model):
    inscription = models.ForeignKey(InscriptionPlan, on_delete=models.CASCADE, related_name="jours_lus")
    numero = models.PositiveSmallIntegerField()
    lu_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inscription", "numero"], name="jour_lu_unique")]


class NoteJournal(models.Model):
    """Journal spirituel : aucune vue d'administration, aucun historique, aucune exposition hors de l'auteur."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notes_journal")
    titre = models.CharField(max_length=160, blank=True, default="")
    texte = models.TextField()
    references = models.CharField("références bibliques", max_length=300, blank=True, default="")
    favori = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]


class SalonPriere(models.Model):
    class Visibilite(models.TextChoices):
        TOUS = "tous", "Toute la communauté"
        ASSEMBLEE = "assemblee", "Mon assemblée"

    serie = models.UUIDField(default=uuid.uuid4, db_index=True, editable=False)
    titre = models.CharField(max_length=160)
    sujets = models.TextField("sujets d'intercession", blank=True, default="")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="salons_priere")
    visibilite = models.CharField(max_length=10, choices=Visibilite.choices, default=Visibilite.TOUS)
    debut = models.DateTimeField(db_index=True)
    duree_minutes = models.PositiveSmallIntegerField(default=60)
    lien_audio = models.URLField("lien du salon audio", help_text="https (Jitsi, Google Meet, Zoom, WhatsApp…)")
    moderateurs = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="salons_moderes")
    annule = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["debut"]
        verbose_name = "salon de prière"
        verbose_name_plural = "salons de prière"

    def clean(self):
        if self.lien_audio and not self.lien_audio.startswith("https://"):
            raise ValidationError({"lien_audio": "Lien https attendu."})
        if self.visibilite == self.Visibilite.ASSEMBLEE and not self.eglise_id:
            raise ValidationError({"eglise": "Précisez l'assemblée."})

    def __str__(self):
        return self.titre


class InscriptionSalon(models.Model):
    salon = models.ForeignKey(SalonPriere, on_delete=models.CASCADE, related_name="inscriptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="salons_priere")
    rappel_envoye = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["salon", "user"], name="inscription_salon_unique")]
