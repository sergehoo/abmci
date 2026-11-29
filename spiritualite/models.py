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
    class Categorie(models.TextChoices):
        BIBLE = "bible", "Toute la Bible"
        CHRONOLOGIQUE = "chronologique", "Chronologique"
        NOUVEAU_TESTAMENT = "nouveau_testament", "Nouveau Testament"
        LIVRE = "livre", "Livre biblique"
        THEMATIQUE = "thematique", "Thématique"
        AUTRE = "autre", "Autre"

    class Public(models.TextChoices):
        TOUS = "tous", "Tous"
        NOUVEAUX_CONVERTIS = "nouveaux_convertis", "Nouveaux convertis"
        JEUNES = "jeunes", "Jeunes"
        FAMILLES = "familles", "Familles"
        RESPONSABLES = "responsables", "Responsables et leaders"

    class StatutPastoral(models.TextChoices):
        AUCUN = "aucun", "Lectures seules (aucun enseignement)"
        BROUILLON = "brouillon", "Enseignements en rédaction"
        EN_VALIDATION = "en_validation", "En validation pastorale"
        VALIDE = "valide", "Validé pastoralement"

    titre = models.CharField(max_length=160)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    description = models.TextField(blank=True, default="")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="plans_lecture", help_text="Vide : plan national")
    version = models.CharField("version biblique", max_length=16, default="LSG")
    publie = models.BooleanField("publié", default=False)
    # Complément INN-32 (plans de lecture biblique)
    categorie = models.CharField(max_length=20, choices=Categorie.choices, default=Categorie.AUTRE, db_index=True)
    theme = models.CharField("thème", max_length=60, blank=True, default="")
    public = models.CharField("public visé", max_length=20, choices=Public.choices, default=Public.TOUS)
    modele = models.SlugField("modèle importé", max_length=60, null=True, blank=True, unique=True,
                              help_text="Code du plan du catalogue officiel (import idempotent)")
    publication_le = models.DateTimeField("publication programmée", null=True, blank=True,
                                          help_text="Vide : visible dès la publication")
    campagne = models.BooleanField("campagne (lecture commune)", default=False)
    campagne_debut = models.DateField("début de la campagne", null=True, blank=True)
    statut_pastoral = models.CharField(max_length=14, choices=StatutPastoral.choices, default=StatutPastoral.AUCUN)
    soumis_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["titre"]
        verbose_name = "plan de lecture"

    @property
    def enseignements_visibles(self):
        """Méditations, prières, questions et applications : exposées seulement après validation pastorale."""
        return self.statut_pastoral == self.StatutPastoral.VALIDE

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
    """[{livre: Genèse, debut: 1, fin: 2}] → « Genèse 1-2 » ; avec versets : « Matthieu 6:5-15 », « Jean 3:1-4:2 »."""
    parties = []
    for l in lectures or []:
        debut, fin = l.get("debut"), l.get("fin") or l.get("debut")
        vd, vf = l.get("verset_debut"), l.get("verset_fin")
        if vd:
            texte = f"{l.get('livre')} {debut}:{vd}"
            if fin != debut:
                texte += f"-{fin}:{vf}" if vf else f"-{fin}"
            elif vf and vf != vd:
                texte += f"-{vf}"
        else:
            texte = f"{l.get('livre')} {debut}" + (f"-{fin}" if fin and fin != debut else "")
        parties.append(texte)
    return " ; ".join(parties)


class JourPlan(models.Model):
    plan = models.ForeignKey(PlanLecture, on_delete=models.CASCADE, related_name="jours")
    numero = models.PositiveSmallIntegerField()
    lectures = models.JSONField(default=list, help_text="[{livre, code, debut, fin, verset_debut?, verset_fin?}]")
    titre = models.CharField(max_length=160, blank=True, default="")
    meditation = models.TextField("méditation", blank=True, default="")
    priere = models.TextField("prière", blank=True, default="")
    question = models.TextField("question de réflexion", blank=True, default="")
    application = models.TextField("application pratique", blank=True, default="")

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
    version = models.CharField("édition choisie", max_length=16, blank=True, default="")
    groupe = models.ForeignKey("GroupeLecture", on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="inscriptions")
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


class NoteJourPlan(models.Model):
    """Note personnelle sur une journée de plan : strictement privée (comme le journal)."""
    inscription = models.ForeignKey(InscriptionPlan, on_delete=models.CASCADE, related_name="notes")
    numero = models.PositiveSmallIntegerField()
    texte = models.TextField(max_length=5000)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inscription", "numero"], name="note_jour_unique")]


class GroupeLecture(models.Model):
    """Lecture collective d'un plan : même date de début, progression agrégée, discussions entre membres."""
    plan = models.ForeignKey(PlanLecture, on_delete=models.CASCADE, related_name="groupes")
    nom = models.CharField(max_length=120)
    debut = models.DateField()
    code = models.CharField("code d'invitation", max_length=12, unique=True)
    createur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    archive = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "groupe de lecture"

    def __str__(self):
        return self.nom


class MembreGroupeLecture(models.Model):
    class Statut(models.TextChoices):
        INVITE = "invite", "Invité"
        MEMBRE = "membre", "Membre"
        REFUSE = "refuse", "A décliné"

    groupe = models.ForeignKey(GroupeLecture, on_delete=models.CASCADE, related_name="membres")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="groupes_lecture")
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.INVITE)
    animateur = models.BooleanField(default=False)
    invite_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["groupe", "user"], name="membre_groupe_lecture_unique")]


class MessageGroupeLecture(models.Model):
    groupe = models.ForeignKey(GroupeLecture, on_delete=models.CASCADE, related_name="messages")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    numero = models.PositiveSmallIntegerField("jour du plan", null=True, blank=True)
    texte = models.TextField(max_length=2000)
    masque = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["groupe", "created_at"])]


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
        GROUPE = "groupe", "Un groupe de la communauté"
        PRIVE = "prive", "Privé (sur invitation)"

    class Mode(models.TextChoices):
        EXTERNE = "externe", "Lien externe (Jitsi, Meet, Zoom…)"
        INTEGRE = "integre", "Salle intégrée (audio, vidéo facultative)"

    class Statut(models.TextChoices):
        PROGRAMME = "programme", "Programmé"
        EN_DIRECT = "en_direct", "En direct"
        TERMINE = "termine", "Terminé"

    class Recurrence(models.TextChoices):
        AUCUNE = "aucune", "Aucune"
        QUOTIDIENNE = "quotidienne", "Chaque jour"
        HEBDOMADAIRE = "hebdomadaire", "Chaque semaine"
        MENSUELLE = "mensuelle", "Chaque mois"

    serie = models.UUIDField(default=uuid.uuid4, db_index=True, editable=False)
    titre = models.CharField(max_length=160)
    sujets = models.TextField("sujets d'intercession", blank=True, default="")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="salons_priere")
    visibilite = models.CharField(max_length=10, choices=Visibilite.choices, default=Visibilite.TOUS)
    debut = models.DateTimeField(db_index=True)
    duree_minutes = models.PositiveSmallIntegerField(default=60)
    lien_audio = models.URLField("lien du salon audio", blank=True, default="",
                                 help_text="Mode externe : https (Jitsi, Google Meet, Zoom, WhatsApp…)")
    moderateurs = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="salons_moderes")
    annule = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    # Salon de prière 2.0 (INN-12) : salle intégrée (LiveKit / WebRTC), organisée par tout membre
    mode = models.CharField(max_length=8, choices=Mode.choices, default=Mode.EXTERNE)
    organisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="salons_organises")
    groupe = models.ForeignKey("communaute.Groupe", on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="salons_priere")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.PROGRAMME, db_index=True)
    recurrence = models.CharField(max_length=12, choices=Recurrence.choices, default=Recurrence.AUCUNE)
    salle = models.CharField("salle (identifiant technique)", max_length=64, null=True, blank=True, unique=True)
    video = models.BooleanField("vidéo autorisée", default=False)
    partage_ecran = models.BooleanField("partage d'écran autorisé", default=False)
    discussion = models.BooleanField("discussion écrite", default=True)
    parole_libre = models.BooleanField("micros ouverts à tous", default=True,
                                       help_text="Sinon, la parole est donnée par l'organisateur (main levée)")
    capacite = models.PositiveSmallIntegerField(default=100)
    annonce = models.BooleanField("annoncé à la communauté", default=False,
                                  help_text="Notification de publication à la portée du salon (console seulement)")
    preparation = models.JSONField("préparation de la Live Bible", default=list, blank=True)
    demarre_le = models.DateTimeField(null=True, blank=True)
    termine_le = models.DateTimeField(null=True, blank=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["debut"]
        verbose_name = "salon de prière"
        verbose_name_plural = "salons de prière"

    def clean(self):
        if self.mode == self.Mode.EXTERNE and not (self.lien_audio or "").startswith("https://"):
            raise ValidationError({"lien_audio": "Lien https attendu."})
        if self.visibilite == self.Visibilite.ASSEMBLEE and not self.eglise_id:
            raise ValidationError({"eglise": "Précisez l'assemblée."})
        if self.visibilite == self.Visibilite.GROUPE and not self.groupe_id:
            raise ValidationError({"groupe": "Précisez le groupe."})

    def save(self, *args, **kwargs):
        if self.mode == self.Mode.INTEGRE and not self.salle:
            self.salle = f"salon-{uuid.uuid4().hex}"
        super().save(*args, **kwargs)

    @property
    def fin(self):
        from datetime import timedelta
        return self.debut + timedelta(minutes=self.duree_minutes)

    def est_animateur(self, user):
        """Organisateur ou co-organisateur (modérateur)."""
        return bool(user and user.is_authenticated and (
            self.organisateur_id == user.pk or self.moderateurs.filter(pk=user.pk).exists()))

    def __str__(self):
        return self.titre


class InscriptionSalon(models.Model):
    class Statut(models.TextChoices):
        INSCRIT = "inscrit", "Inscrit"
        INVITE = "invite", "Invité"
        ACCEPTE = "accepte", "Invitation acceptée"
        DECLINE = "decline", "Invitation déclinée"

    salon = models.ForeignKey(SalonPriere, on_delete=models.CASCADE, related_name="inscriptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="salons_priere")
    rappel_envoye = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.INSCRIT)
    invite_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    rappels = models.JSONField("rappels envoyés", default=list, blank=True)
    exclu = models.BooleanField(default=False)
    present_le = models.DateTimeField(null=True, blank=True)
    duree_presence = models.PositiveIntegerField("secondes de présence", default=0)
    connecte_depuis = models.DateTimeField(null=True, blank=True)
    rappel_actif = models.BooleanField("rappels de la séance", default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["salon", "user"], name="inscription_salon_unique")]

    @property
    def participe(self):
        return self.statut in (self.Statut.INSCRIT, self.Statut.ACCEPTE) and not self.exclu


class EvenementSalon(models.Model):
    """Journal du salon : modération, démarrage, fin, présences (webhooks idempotents par identifiant)."""
    salon = models.ForeignKey(SalonPriere, on_delete=models.CASCADE, related_name="evenements")
    type = models.CharField(max_length=40)
    acteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name="+")
    cible = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="+")
    details = models.JSONField(default=dict, blank=True)
    cle_externe = models.CharField(max_length=80, null=True, blank=True, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["salon", "created_at"])]


class NoteCarnetSalon(models.Model):
    """Carnet de séance (Live Bible) : passages retenus et notes partagées avec les participants du salon."""
    salon = models.ForeignKey(SalonPriere, on_delete=models.CASCADE, related_name="carnet")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    reference = models.JSONField(default=dict, blank=True)
    texte = models.TextField(max_length=2000, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
