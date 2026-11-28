"""« Connais ton Église » (INN-31) : contenus institutionnels de l'ABMCI.

Flux éditorial : un rédacteur (communication.create / update) écrit un brouillon et le soumet ; un validateur
(communication.manage), autre que l'auteur de la soumission, le publie. La publication fige une **version publiée**
(instantané) : c'est la seule que l'API publique expose. Modifier un contenu publié n'affecte donc pas le public
tant que la nouvelle version n'est pas validée. Tout changement est historisé (django-simple-history) et tracé
(journal d'audit de la console).

Les assemblées, la médiathèque, les événements, la pastorale et les dons ne sont pas recopiés ici : une rubrique
peut renvoyer vers le module existant (`module_lie`)."""
import hashlib
import json

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from abmci.utils.fichiers import NomAleatoire

from . import balisage


class Statut(models.TextChoices):
    BROUILLON = "brouillon", "Brouillon"
    EN_VALIDATION = "en_validation", "En attente de validation"
    PUBLIE = "publie", "Publié"
    ARCHIVE = "archive", "Archivé"


class ContenuEditorial(models.Model):
    ordre = models.PositiveSmallIntegerField(default=0)
    statut = models.CharField(max_length=14, choices=Statut.choices, default=Statut.BROUILLON, db_index=True)
    version_publiee = models.JSONField(null=True, blank=True, editable=False,
                                       help_text="Instantané validé, seul exposé publiquement")
    publie_le = models.DateTimeField(null=True, blank=True)
    soumis_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    soumis_le = models.DateTimeField(null=True, blank=True)
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    commentaire_validation = models.CharField(max_length=500, blank=True, default="")
    source_url = models.URLField("source officielle", max_length=300, blank=True, default="")
    cle_import = models.CharField(max_length=120, blank=True, default="", db_index=True, editable=False,
                                  help_text="Clé stable de l'élément dans les données officielles importées")
    empreinte_import = models.CharField(max_length=140, blank=True, default="", editable=False,
                                        help_text="« source:contenu » à l'import : une ré-importation ne remplace "
                                                  "pas un contenu modifié depuis par la rédaction")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords(inherit=True)

    # Champs recopiés dans la version publiée (définis par chaque modèle)
    CHAMPS_PUBLICS = ()
    CHAMPS_TEXTE = ()  # champs en texte enrichi, nettoyés à l'enregistrement

    class Meta:
        abstract = True
        ordering = ["ordre", "pk"]

    def clean(self):
        super().clean()
        for champ in self.CHAMPS_TEXTE:
            setattr(self, champ, balisage.nettoyer(getattr(self, champ)))

    def save(self, *args, **kwargs):
        for champ in self.CHAMPS_TEXTE:
            setattr(self, champ, balisage.nettoyer(getattr(self, champ)))
        super().save(*args, **kwargs)

    def instantane(self):
        donnees = {}
        for champ in self.CHAMPS_PUBLICS:
            valeur = getattr(self, champ)
            if hasattr(valeur, "name"):  # fichier : chemin dans le stockage
                valeur = valeur.name or ""
            elif hasattr(valeur, "pk"):
                valeur = valeur.pk
            donnees[champ] = valeur
        return donnees

    def empreinte_contenu(self):
        return hashlib.sha256(json.dumps(self.instantane(), sort_keys=True, default=str).encode()).hexdigest()

    @property
    def modifie_depuis_publication(self):
        return bool(self.version_publiee) and self.version_publiee != self.instantane()

    # -- flux éditorial ---------------------------------------------------------------------------------------
    def soumettre(self, user):
        if self.statut == Statut.EN_VALIDATION:
            raise ValidationError("Ce contenu attend déjà sa validation.")
        if self.statut == Statut.PUBLIE and not self.modifie_depuis_publication:
            raise ValidationError("Aucune modification à valider depuis la dernière publication.")
        self.statut, self.soumis_par, self.soumis_le, self.commentaire_validation = (
            Statut.EN_VALIDATION, user, timezone.now(), "")
        self.save()

    def publier(self, user):
        if self.statut != Statut.EN_VALIDATION:
            raise ValidationError("Seul un contenu soumis à validation peut être publié.")
        if self.soumis_par_id and user and self.soumis_par_id == user.pk:
            raise ValidationError("La validation éditoriale doit être faite par une autre personne que l'auteur "
                                  "de la soumission.")
        maintenant = timezone.now()
        self.version_publiee = self.instantane()
        self.statut, self.valide_par, self.valide_le, self.publie_le = Statut.PUBLIE, user, maintenant, maintenant
        self.save()

    def renvoyer(self, user, commentaire):
        if self.statut != Statut.EN_VALIDATION:
            raise ValidationError("Seul un contenu soumis à validation peut être renvoyé en rédaction.")
        self.statut, self.commentaire_validation = Statut.BROUILLON, (commentaire or "")[:500]
        self.save()

    def archiver(self, user):
        self.statut, self.version_publiee, self.publie_le = Statut.ARCHIVE, None, None
        self.save()

    def marquer_modifie(self):
        """Après une modification de la version de travail : un contenu publié repasse en brouillon (la version
        publiée reste en ligne jusqu'à la prochaine validation)."""
        if self.statut in (Statut.PUBLIE, Statut.EN_VALIDATION) and self.modifie_depuis_publication:
            self.statut = Statut.BROUILLON
        elif self.statut == Statut.EN_VALIDATION:
            self.statut = Statut.BROUILLON


class ModuleLie(models.TextChoices):
    AUCUN = "", "Aucun"
    ASSEMBLEES = "assemblees", "Assemblées (carte et annuaire)"
    EVENEMENTS = "evenements", "Événements (agenda)"
    MEDIATHEQUE = "mediatheque", "Médiathèque et cultes en direct (ABMCI TV)"
    PASTORALE = "pastorale", "Rendez-vous pastoral"
    DONS = "dons", "Dons et offrandes"
    INSCRIPTION = "inscription", "Créer un compte / nous rejoindre"


# Noms imprévisibles (même règle que les fichiers privés) ; sérialisables dans les migrations
chemin_rubrique, chemin_article, chemin_dirigeant, chemin_ministere, chemin_media = (
    NomAleatoire(f"connais-eglise/{d}/") for d in ("rubriques", "articles", "dirigeants", "ministeres", "medias"))


class Rubrique(ContenuEditorial):
    """Rubrique du module (« Notre histoire », « Notre doctrine »…). Code stable utilisé par les applications."""
    code = models.SlugField(max_length=40, unique=True)
    titre = models.CharField(max_length=120)
    sous_titre = models.CharField(max_length=200, blank=True, default="")
    icone = models.CharField(max_length=40, blank=True, default="",
                             help_text="Nom d'icône (ex. history, menu_book, groups) interprété par chaque client")
    image = models.ImageField(upload_to=chemin_rubrique, null=True, blank=True)
    introduction = models.TextField(blank=True, default="")
    module_lie = models.CharField(max_length=20, choices=ModuleLie.choices, blank=True, default="")
    lien_externe = models.URLField(max_length=300, blank=True, default="",
                                   help_text="Lien officiel (liste blanche), ex. librairie.abmci.com")
    libelle_lien = models.CharField(max_length=80, blank=True, default="")

    CHAMPS_PUBLICS = ("code", "titre", "sous_titre", "icone", "image", "introduction", "module_lie", "lien_externe",
                      "libelle_lien")
    CHAMPS_TEXTE = ("introduction",)

    class Meta(ContenuEditorial.Meta):
        verbose_name = "rubrique"

    def clean(self):
        super().clean()
        if self.lien_externe and not balisage.lien_autorise(self.lien_externe):
            raise ValidationError({"lien_externe": "Domaine non autorisé (liste blanche des sites officiels)."})

    def __str__(self):
        return self.titre


class Article(ContenuEditorial):
    rubrique = models.ForeignKey(Rubrique, on_delete=models.CASCADE, related_name="articles")
    titre = models.CharField(max_length=200)
    slug = models.SlugField(max_length=90)
    resume = models.CharField("résumé", max_length=400, blank=True, default="")
    contenu = models.TextField(blank=True, default="")
    image = models.ImageField(upload_to=chemin_article, null=True, blank=True)
    video_url = models.URLField("vidéo YouTube", max_length=300, blank=True, default="")

    CHAMPS_PUBLICS = ("rubrique", "titre", "slug", "resume", "contenu", "image", "video_url")
    CHAMPS_TEXTE = ("contenu",)

    class Meta(ContenuEditorial.Meta):
        constraints = [models.UniqueConstraint(fields=["rubrique", "slug"], name="article_slug_unique_par_rubrique")]

    def clean(self):
        super().clean()
        if self.video_url and not balisage.identifiant_youtube(self.video_url):
            raise ValidationError({"video_url": "Seules les vidéos YouTube sont acceptées."})

    def __str__(self):
        return self.titre


class Dirigeant(ContenuEditorial):
    nom = models.CharField(max_length=120)
    fonction = models.CharField(max_length=160)
    resume = models.CharField("présentation courte", max_length=400, blank=True, default="")
    biographie = models.TextField(blank=True, default="")
    photo = models.ImageField(upload_to=chemin_dirigeant, null=True, blank=True)

    CHAMPS_PUBLICS = ("nom", "fonction", "resume", "biographie", "photo")
    CHAMPS_TEXTE = ("biographie",)

    class Meta(ContenuEditorial.Meta):
        verbose_name = "dirigeant"

    def __str__(self):
        return self.nom


class Ministere(ContenuEditorial):
    nom = models.CharField(max_length=120)
    slug = models.SlugField(max_length=90, unique=True)
    accroche = models.CharField(max_length=160, blank=True, default="")
    description = models.TextField(blank=True, default="")
    image = models.ImageField(upload_to=chemin_ministere, null=True, blank=True)

    CHAMPS_PUBLICS = ("nom", "slug", "accroche", "description", "image")
    CHAMPS_TEXTE = ("description",)

    class Meta(ContenuEditorial.Meta):
        verbose_name = "ministère"

    def __str__(self):
        return self.nom


class Media(ContenuEditorial):
    """Galerie : image importée ou vidéo YouTube, rattachée à une rubrique et insérable dans un texte."""
    class Type(models.TextChoices):
        IMAGE = "image", "Image"
        VIDEO = "video", "Vidéo YouTube"

    rubrique = models.ForeignKey(Rubrique, on_delete=models.SET_NULL, null=True, blank=True, related_name="medias")
    type = models.CharField(max_length=5, choices=Type.choices, default=Type.IMAGE)
    titre = models.CharField(max_length=160, blank=True, default="")
    legende = models.CharField("légende", max_length=300, blank=True, default="")
    credit = models.CharField("crédit", max_length=160, blank=True, default="")
    image = models.ImageField(upload_to=chemin_media, null=True, blank=True)
    video_url = models.URLField(max_length=300, blank=True, default="")

    CHAMPS_PUBLICS = ("rubrique", "type", "titre", "legende", "credit", "image", "video_url")

    class Meta(ContenuEditorial.Meta):
        verbose_name = "média"

    def clean(self):
        super().clean()
        if self.type == self.Type.VIDEO and not balisage.identifiant_youtube(self.video_url):
            raise ValidationError({"video_url": "Lien YouTube attendu pour une vidéo."})
        if self.type == self.Type.IMAGE and not self.image:
            raise ValidationError({"image": "Image requise."})

    def __str__(self):
        return self.titre or f"Média {self.pk}"


MODELES = {"rubriques": Rubrique, "articles": Article, "dirigeants": Dirigeant, "ministeres": Ministere,
           "medias": Media}
