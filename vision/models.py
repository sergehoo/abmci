"""Vision spirituelle : thèmes annuels et mensuels officiels, temps forts de l'agenda ABMCI, référentiel de versets
par thème et circonstance, Parole du jour (historique) et préférences de notification.

Les contenus officiels (titre, passages, exhortation, credo, visuel) sont saisis par l'équipe et validés
pastoralement : rien n'est généré. Le texte biblique est toujours lu dans les éditions enregistrées."""
from datetime import time

from django.conf import settings
from django.db import models
from django.db.models import Q


class ThemeSpirituel(models.Model):
    class Niveau(models.TextChoices):
        ANNUEL = "annuel", "Thème annuel"
        MENSUEL = "mensuel", "Thème mensuel"

    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        EN_VALIDATION = "en_validation", "En validation pastorale"
        VALIDE = "valide", "Validé"
        RETIRE = "retire", "Retiré"

    niveau = models.CharField(max_length=8, choices=Niveau.choices, default=Niveau.ANNUEL)
    annee = models.PositiveSmallIntegerField("année")
    mois = models.PositiveSmallIntegerField(null=True, blank=True, help_text="1 à 12 pour un thème mensuel")
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="themes_mois",
                               help_text="Thème annuel de rattachement")
    titre = models.CharField(max_length=160)
    sous_titre = models.CharField(max_length=200, blank=True, default="")
    debut = models.DateField("début")
    fin = models.DateField()
    references = models.JSONField("passages", default=list, blank=True, help_text="« Ésaïe 60:20-22 », …")
    version = models.CharField("édition biblique", max_length=16, default="LSG")
    exhortation = models.TextField(blank=True, default="", help_text="Texte enrichi (format restreint)")
    credo = models.TextField(blank=True, default="", help_text="Une déclaration par ligne")
    auteur = models.CharField(max_length=120, blank=True, default="", help_text="Auteur de l'exhortation")
    visuel = models.ImageField(upload_to="vision/visuels/", null=True, blank=True, help_text="Visuel officiel HD")
    visuel_web = models.ImageField(upload_to="vision/web/", null=True, blank=True, editable=False)
    audio = models.FileField(upload_to="vision/audio/", null=True, blank=True, help_text="Exhortation audio")
    credo_audio = models.FileField(upload_to="vision/audio/", null=True, blank=True)
    video_url = models.URLField(blank=True, default="")
    themes = models.JSONField("thèmes de la Parole du jour", default=list, blank=True)
    fond = models.CharField(max_length=10, default="aube")
    statut = models.CharField(max_length=14, choices=Statut.choices, default=Statut.BROUILLON, db_index=True)
    publier_fil = models.BooleanField("publier dans le fil au lancement", default=True)
    notifier = models.BooleanField("notifier au lancement", default=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    soumis_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    soumis_le = models.DateTimeField(null=True, blank=True)
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    motif = models.TextField("observations pastorales", blank=True, default="")
    lance_le = models.DateTimeField("lancement officiel", null=True, blank=True)
    publication = models.ForeignKey("communaute.Publication", on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-debut", "niveau"]
        constraints = [
            models.UniqueConstraint(fields=["annee"], condition=Q(niveau="annuel") & ~Q(statut="retire"),
                                    name="vision_un_theme_annuel"),
            models.UniqueConstraint(fields=["annee", "mois"], condition=Q(niveau="mensuel") & ~Q(statut="retire"),
                                    name="vision_un_theme_mensuel"),
        ]

    def __str__(self):
        return f"{self.titre} ({self.annee}{f'-{self.mois:02d}' if self.mois else ''})"

    @property
    def publie(self):
        return self.statut == self.Statut.VALIDE


class TempsFort(models.Model):
    """Agenda ABMCI pris en compte par la Parole du jour : culte à thème, convention, jeûne, prière, événement."""
    class Type(models.TextChoices):
        CULTE = "culte", "Thème de culte"
        CONVENTION = "convention", "Convention"
        JEUNE = "jeune", "Jeûne"
        PRIERE = "priere", "Temps de prière"
        NATIONAL = "national", "Événement national"
        LOCAL = "local", "Événement local"

    titre = models.CharField(max_length=160)
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.CULTE)
    debut = models.DateField("début")
    fin = models.DateField()
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True, related_name="+",
                               help_text="Vide : temps fort national")
    evenement = models.ForeignKey("event.Evenement", on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="+")
    references = models.JSONField("passages", default=list, blank=True)
    themes = models.JSONField(default=list, blank=True)
    description = models.TextField(blank=True, default="")
    actif = models.BooleanField(default=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["debut", "id"]
        indexes = [models.Index(fields=["debut", "fin"])]

    def __str__(self):
        return self.titre


class VersetReferentiel(models.Model):
    """Passage du référentiel de la Parole du jour (référence seulement : le texte est lu dans l'édition)."""
    class Statut(models.TextChoices):
        PROPOSE = "propose", "Proposé (à valider)"
        VALIDE = "valide", "Validé"
        ECARTE = "ecarte", "Écarté"

    class Source(models.TextChoices):
        CATALOGUE = "catalogue", "Catalogue de référence"
        EQUIPE = "equipe", "Équipe"
        IA = "ia", "Suggestion IA"

    cle = models.CharField(max_length=24, unique=True, help_text="LIVRE.chapitre.verset-fin")
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    themes = models.JSONField(default=list, blank=True)
    circonstances = models.JSONField(default=list, blank=True)
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.PROPOSE, db_index=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.EQUIPE)
    justification = models.CharField(max_length=300, blank=True, default="")
    propose_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["livre", "chapitre", "verset"]

    def __str__(self):
        return self.cle


class ParoleDuJour(models.Model):
    """Parole du jour retenue (nationale, ou propre à une assemblée lors d'un temps fort local) : historique."""
    class Source(models.TextChoices):
        PROGRAMME = "programme", "Verset officiel programmé"
        CELEBRATION = "celebration", "Célébration chrétienne"
        EVENEMENT = "evenement", "Temps fort ABMCI"
        THEME = "theme", "Thème spirituel"
        QUOTIDIEN = "quotidien", "Sélection quotidienne"
        SECOURS = "secours", "Sélection automatique"

    date = models.DateField(db_index=True)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    cle = models.CharField(max_length=24, db_index=True)
    livre = models.CharField(max_length=3)
    chapitre = models.PositiveSmallIntegerField()
    verset = models.PositiveSmallIntegerField()
    verset_fin = models.PositiveSmallIntegerField(null=True, blank=True)
    version = models.CharField(max_length=16, default="LSG")
    reference = models.CharField(max_length=80)
    texte = models.TextField()
    source = models.CharField(max_length=12, choices=Source.choices)
    circonstance = models.CharField(max_length=24, blank=True, default="")
    contexte = models.CharField(max_length=200, blank=True, default="", help_text="Libellé affiché")
    fond = models.CharField(max_length=10, default="aube")
    meditation = models.TextField(blank=True, default="")
    theme = models.ForeignKey(ThemeSpirituel, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    temps_fort = models.ForeignKey(TempsFort, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(fields=["date"], condition=Q(eglise__isnull=True), name="vision_parole_nationale"),
            models.UniqueConstraint(fields=["date", "eglise"], condition=Q(eglise__isnull=False),
                                    name="vision_parole_eglise"),
        ]

    def __str__(self):
        return f"{self.date} {self.reference}"


class PreferenceParole(models.Model):
    """Notification quotidienne de la Parole du jour à l'heure choisie (06:00 par défaut)."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preference_parole")
    actif = models.BooleanField(default=True)
    heure = models.TimeField(default=time(6, 0))
    updated_at = models.DateTimeField(auto_now=True)


class EnvoiParole(models.Model):
    """Déduplication : une notification de Parole du jour par personne et par jour."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    envoye_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "date"], name="vision_envoi_unique")]
