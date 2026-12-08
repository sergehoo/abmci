"""Bible 2.0 (INN-32) : imports, correspondances de versification, références croisées, données personnelles
synchronisées et statistiques agrégées. Les éditions et les versets restent dans `fidele` (API historiques).

Données personnelles (surlignages, notes, favoris, historique, préférences) : strictement privées — ni console, ni
administration Django, ni historique ; supprimées avec le compte (cascade)."""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from abmci.services.stockage_prive import stockage
from abmci.utils.fichiers import NomAleatoire


class ImportBible(models.Model):
    class Format(models.TextChoices):
        USFM = "usfm", "USFM (fichiers .usfm / .sfm, archive .zip)"
        USX = "usx", "USX (XML, archive .zip)"
        JSON = "json", "JSON"
        SQLITE = "sqlite", "SQLite"
        VPL = "vpl", "VPL / SQL (ebible.org)"

    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente"
        EN_COURS = "en_cours", "En cours"
        TERMINE = "termine", "Terminé"
        ECHEC = "echec", "Échec"

    version = models.ForeignKey("fidele.BibleVersion", on_delete=models.CASCADE, related_name="imports")
    format = models.CharField(max_length=6, choices=Format.choices)
    # Stockage privé : un texte sous licence ne doit jamais être servi par /media/
    fichier = models.FileField(storage=stockage, upload_to=NomAleatoire("bible/imports/"), max_length=300)
    nom_fichier = models.CharField(max_length=200, blank=True, default="")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.EN_ATTENTE)
    rapport = models.JSONField(default=dict, blank=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    termine_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class CorrespondanceVerset(models.Model):
    """Correspondance de versification : versets [debut, fin] du chapitre `chapitre` de l'édition `source` → chapitre
    `chapitre_cible`, verset + `decalage` dans la numérotation de référence (King James). Ex. Louis Segond, Psaume 51,
    versets 3-21 → 1-19 (décalage −2). Règles dérivées automatiquement (bible.correspondances)."""
    source = models.CharField(max_length=16, help_text="Code de l'édition")
    cible = models.CharField(max_length=16, default="KJV", help_text="Numérotation de référence")
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset_debut = models.PositiveSmallIntegerField()
    verset_fin = models.PositiveSmallIntegerField()
    chapitre_cible = models.PositiveSmallIntegerField()
    decalage = models.SmallIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["source", "cible", "livre", "chapitre"])]


class ReferenceCroisee(models.Model):
    """Références croisées (OpenBible.info, CC BY) : de (livre, chapitre, verset) vers un passage, votes de pertinence."""
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    vers_livre = models.CharField(max_length=3)
    vers_chapitre = models.PositiveSmallIntegerField()
    vers_verset = models.PositiveSmallIntegerField()
    vers_chapitre_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    vers_verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    votes = models.IntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["livre", "chapitre", "verset", "-votes"], name="refcroisee_source")]


class VersetDuJourProgramme(models.Model):
    """Verset du jour choisi par la console pour une date (national) : prioritaire sur la sélection automatique."""
    date = models.DateField(unique=True)
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    version = models.CharField(max_length=16, default="LSG")
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    # Parole du jour (Vision spirituelle) : méditation et audio facultatifs ; un brouillon n'est jamais diffusé
    meditation = models.TextField("méditation", blank=True, default="")
    audio = models.FileField(upload_to="vision/parole/", null=True, blank=True)
    statut = models.CharField(max_length=10, choices=[("brouillon", "Brouillon"), ("valide", "Validé")],
                              default="valide")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    class Meta:
        ordering = ["-date"]


class StatistiqueBible(models.Model):
    """Compteurs agrégés par jour, édition et usage — aucune donnée personnelle."""
    class Metrique(models.TextChoices):
        LECTURE = "lecture", "Chapitres lus"
        RECHERCHE = "recherche", "Recherches"
        COMPARAISON = "comparaison", "Comparaisons"
        TELECHARGEMENT = "telechargement", "Téléchargements hors ligne"

    date = models.DateField(default=timezone.localdate)
    version = models.CharField(max_length=16)
    metrique = models.CharField(max_length=15, choices=Metrique.choices)
    compte = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["date", "version", "metrique"], name="stat_bible_unique")]


# --------------------------------------------------------------------------- données personnelles synchronisées
class DonneePersonnelle(models.Model):
    """Synchronisation idempotente : identifiant choisi par l'appareil, « dernier modifié gagne », suppression logique
    (pour propager une suppression aux autres appareils)."""
    uuid = models.UUIDField(default=uuid.uuid4, unique=True)
    modifie_le = models.DateTimeField(default=timezone.now, db_index=True)
    supprime = models.BooleanField(default=False)

    class Meta:
        abstract = True


class SurlignageBible(DonneePersonnelle):
    COULEURS = ("jaune", "vert", "bleu", "rose", "violet")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="surlignages_bible")
    version = models.CharField(max_length=16)
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    couleur = models.CharField(max_length=10, default="jaune")

    class Meta:
        indexes = [models.Index(fields=["user", "modifie_le"])]


class NoteBible(DonneePersonnelle):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notes_bible")
    version = models.CharField(max_length=16, blank=True, default="")
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    texte = models.TextField(max_length=10_000)

    class Meta:
        indexes = [models.Index(fields=["user", "modifie_le"])]


class FavoriBible(DonneePersonnelle):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favoris_bible")
    version = models.CharField(max_length=16, blank=True, default="")
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "modifie_le"])]


class LectureBible(DonneePersonnelle):
    """Historique de lecture (un enregistrement par chapitre ouvert) ; le plus récent sert de reprise."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lectures_bible")
    version = models.CharField(max_length=16)
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField(default=1)

    class Meta:
        indexes = [models.Index(fields=["user", "-modifie_le"])]


class PreferencesBible(models.Model):
    """Confort de lecture et versions préférées, synchronisés entre appareils (dernier modifié gagne)."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences_bible")
    donnees = models.JSONField(default=dict)
    modifie_le = models.DateTimeField(default=timezone.now)
