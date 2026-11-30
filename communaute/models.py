"""Réseau social Alliance Connect (cahier INN-01 fil d'actualité, INN-02 communautés, MOB-15 signalement
et blocage). Activé par le feature flag « reseau_social » ; modération réversible (masquage motivé)."""
from django.conf import settings
from django.db import models

User = settings.AUTH_USER_MODEL


class Moderable(models.Model):
    masque = models.BooleanField(default=False, db_index=True)
    masque_motif = models.CharField(max_length=300, blank=True, default="")
    masque_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    masque_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True


class Groupe(models.Model):
    class Categorie(models.TextChoices):
        JEUNESSE = "jeunesse", "Jeunesse"
        FEMMES = "femmes", "Femmes"
        HOMMES = "hommes", "Hommes"
        COUPLES = "couples", "Couples"
        CHORALE = "chorale", "Chorale"
        ETUDIANTS = "etudiants", "Étudiants"
        PROFESSIONNELS = "professionnels", "Professionnels"
        DIASPORA = "diaspora", "Diaspora"
        PRIERE = "priere", "Prière"
        AUTRE = "autre", "Autre"

    class Visibilite(models.TextChoices):
        PUBLIC = "public", "Public (adhésion libre)"
        PRIVE = "prive", "Privé (adhésion validée)"

    nom = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    categorie = models.CharField(max_length=20, choices=Categorie.choices, default=Categorie.AUTRE)
    visibilite = models.CharField(max_length=10, choices=Visibilite.choices, default=Visibilite.PUBLIC)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="groupes", help_text="Vide : groupe national.")
    actif = models.BooleanField(default=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("nom",)

    def __str__(self):
        return self.nom


class Adhesion(models.Model):
    class Role(models.TextChoices):
        MEMBRE = "membre", "Membre"
        RESPONSABLE = "responsable", "Responsable"

    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente"
        ACTIF = "actif", "Active"

    groupe = models.ForeignKey(Groupe, on_delete=models.CASCADE, related_name="adhesions")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="adhesions_groupes")
    role = models.CharField(max_length=12, choices=Role.choices, default=Role.MEMBRE)
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.ACTIF)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("groupe", "user")]


class Publication(Moderable):
    class Visibilite(models.TextChoices):
        TOUS = "tous", "Toute la communauté"
        ASSEMBLEE = "assemblee", "Mon assemblée"
        # Choix explicite de l'auteur : lisible par lien hors de l'application (non-inscrits compris)
        PUBLIC = "public", "Public (lien ouvert à tous)"

    auteur = models.ForeignKey(User, on_delete=models.CASCADE, related_name="publications")
    texte = models.TextField(blank=True, default="")
    groupe = models.ForeignKey(Groupe, on_delete=models.CASCADE, null=True, blank=True, related_name="publications")
    # Assemblée de l'auteur au moment de publier : cloisonnement de la modération et visibilité « assemblée »
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    visibilite = models.CharField(max_length=10, choices=Visibilite.choices, default=Visibilite.TOUS)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    modifie_le = models.DateTimeField(auto_now=True)
    # Republication : publication d'origine (auteur et contenu conservés) ; texte = commentaire du republiant
    origine = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="republications")
    republication = models.BooleanField(default=False)  # conservé si l'origine est supprimée
    # Partage universel : référence structurée au contenu source (type, identifiant, options), jamais une copie —
    # la carte est recalculée pour chaque lecteur avec ses propres droits (voir communaute.partage_universel)
    contenu = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [models.Index(fields=["groupe", "-created_at"]), models.Index(fields=["eglise", "-created_at"]),
                   models.Index(fields=["-created_at", "-id"], name="publication_fil_curseur")]


class PublicationImage(models.Model):
    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="communaute/%Y/%m/")
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("ordre", "pk")


class PublicationMedia(models.Model):
    """Pièce jointe vidéo (MP4), audio ou PDF d'une publication (les photos restent dans PublicationImage)."""

    class Type(models.TextChoices):
        VIDEO = "video", "Vidéo"
        AUDIO = "audio", "Audio"
        PDF = "pdf", "Document PDF"

    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, related_name="medias")
    type = models.CharField(max_length=5, choices=Type.choices)
    fichier = models.FileField(upload_to="communaute/medias/%Y/%m/")
    nom = models.CharField(max_length=200, blank=True, default="")
    taille = models.PositiveIntegerField(default=0)
    mime = models.CharField(max_length=100, blank=True, default="")
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("ordre", "pk")


class PartagePublication(models.Model):
    """Action de partage. Interne (republication, groupe, message) : effective. Externe : ouverture de l'application
    choisie ou copie du lien — l'envoi réel hors d'Alliance Connect n'est pas mesurable et n'est pas présenté comme tel."""

    class Canal(models.TextChoices):
        REPUBLICATION = "republication", "Republication"
        GROUPE = "groupe", "Partage dans un groupe"
        MESSAGERIE = "messagerie", "Envoi en message"
        WHATSAPP = "whatsapp", "WhatsApp"
        FACEBOOK = "facebook", "Facebook"
        TELEGRAM = "telegram", "Telegram"
        SMS = "sms", "SMS"
        COPIE = "copie", "Copie du lien"
        NATIF = "natif", "Menu de partage du téléphone"
        STORY = "story", "Partage en story"
        SALON = "salon", "Discussion d'un salon de prière"

    INTERNES = (Canal.REPUBLICATION, Canal.GROUPE, Canal.MESSAGERIE, Canal.STORY, Canal.SALON)

    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, related_name="partages")
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    canal = models.CharField(max_length=14, choices=Canal.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["publication", "canal"])]


class PartageContenu(models.Model):
    """Partage d'un contenu autre qu'une publication (verset, prédication, événement, salon…) : compteur réel par
    contenu et par canal. Interne : effectif ; externe : ouverture de l'application choisie (envoi non mesurable)."""
    type = models.CharField(max_length=20)
    ident = models.CharField(max_length=80)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    canal = models.CharField(max_length=14)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["type", "ident"])]


class VuePublication(models.Model):
    """Lecture d'une publication : un membre compte une fois ; un visiteur du lien public, une fois par session
    (empreinte non réversible, aucune donnée personnelle)."""
    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, related_name="vues")
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    cle = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["publication", "user"], condition=models.Q(user__isnull=False), name="vue_unique_membre"),
            models.UniqueConstraint(fields=["publication", "cle"], condition=models.Q(user__isnull=True), name="vue_unique_visiteur"),
        ]


class PreferencesCommunaute(models.Model):
    """Notifications du réseau social choisies par le membre."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences_communaute")
    notif_republications = models.BooleanField("republications de mes publications", default=True)
    notif_commentaires = models.BooleanField("commentaires sur mes publications", default=True)

    @classmethod
    def de(cls, user_id):
        return cls.objects.filter(user_id=user_id).first() or cls(user_id=user_id)


class ApercuLien(models.Model):
    """Cache des métadonnées d'un lien publié (oEmbed / Open Graph), partagé par toutes les publications."""

    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente"
        OK = "ok", "Récupéré"
        ERREUR = "erreur", "Erreur"

    cle = models.CharField(max_length=64, unique=True)  # SHA-256 de l'URL normalisée
    url = models.TextField()
    type = models.CharField(max_length=12, default="page")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.EN_ATTENTE, db_index=True)
    titre = models.CharField(max_length=300, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    image = models.TextField(blank=True, default="")
    site = models.CharField(max_length=120, blank=True, default="")
    fournisseur = models.CharField(max_length=60, blank=True, default="")
    auteur = models.CharField(max_length=120, blank=True, default="")
    duree = models.PositiveIntegerField(null=True, blank=True)
    video_id = models.CharField(max_length=20, blank=True, default="")
    vertical = models.BooleanField(default=False)
    integrable = models.BooleanField(default=False)
    depart = models.PositiveIntegerField(default=0)
    media_url = models.TextField(blank=True, default="")
    mime = models.CharField(max_length=100, blank=True, default="")
    taille = models.BigIntegerField(null=True, blank=True)
    erreur = models.CharField(max_length=200, blank=True, default="")
    essais = models.PositiveSmallIntegerField(default=0)
    recupere_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.type} · {self.url[:80]}"


class Reaction(models.Model):
    class Type(models.TextChoices):
        AMEN = "amen", "Amen"
        COEUR = "coeur", "J'aime"
        PRIERE = "priere", "Je prie"
        CLAP = "clap", "Acclamer"  # quatrième réaction officielle (type technique CLAP, libellé « Acclamer »)

    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, related_name="reactions")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="reactions_communaute")
    type = models.CharField(max_length=10, choices=Type.choices, default=Type.AMEN)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("publication", "user")]


class Commentaire(Moderable):
    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, related_name="commentaires")
    auteur = models.ForeignKey(User, on_delete=models.CASCADE, related_name="commentaires_communaute")
    texte = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("created_at",)


class ReactionCommentaire(models.Model):
    """Réaction à un commentaire (mêmes types que les publications : Amen, J'aime, Je prie, Acclamer)."""
    commentaire = models.ForeignKey("Commentaire", on_delete=models.CASCADE, related_name="reactions")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    type = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["commentaire", "user"], name="reaction_commentaire_unique")]


class Signalement(models.Model):
    class Motif(models.TextChoices):
        SPAM = "spam", "Spam ou publicité"
        INAPPROPRIE = "inapproprie", "Contenu inapproprié"
        HARCELEMENT = "harcelement", "Harcèlement"
        FAUSSE_INFO = "fausse_info", "Fausse information"
        DONNEES = "donnees", "Données personnelles exposées"
        AUTRE = "autre", "Autre"

    class Statut(models.TextChoices):
        OUVERT = "ouvert", "À traiter"
        TRAITE = "traite", "Contenu masqué"
        REJETE = "rejete", "Sans suite"

    auteur = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="signalements_emis")
    publication = models.ForeignKey(Publication, on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="signalements")
    commentaire = models.ForeignKey(Commentaire, on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="signalements")
    utilisateur = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True,
                                    related_name="signalements_recus")
    # Message privé signalé par l'un des participants : seul ce message est soumis aux modérateurs
    message = models.ForeignKey("messagerie.Message", on_delete=models.CASCADE, null=True, blank=True,
                                related_name="signalements")
    story = models.ForeignKey("Story", on_delete=models.CASCADE, null=True, blank=True, related_name="signalements")
    motif = models.CharField(max_length=15, choices=Motif.choices)
    details = models.CharField(max_length=1000, blank=True, default="")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.OUVERT, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    traite_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    traite_le = models.DateTimeField(null=True, blank=True)
    decision = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        ordering = ("-created_at",)
        constraints = [models.CheckConstraint(
            check=models.Q(publication__isnull=False) | models.Q(commentaire__isnull=False)
            | models.Q(utilisateur__isnull=False) | models.Q(message__isnull=False) | models.Q(story__isnull=False),
            name="signalement_avec_cible")]


class Blocage(models.Model):
    """Un utilisateur bloqué ne voit plus les contenus de celui qui le bloque, et inversement."""
    bloqueur = models.ForeignKey(User, on_delete=models.CASCADE, related_name="blocages_emis")
    bloque = models.ForeignKey(User, on_delete=models.CASCADE, related_name="blocages_recus")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("bloqueur", "bloque")]


class Story(Moderable):
    """Story (cahier INN-04) : photo ou texte visible 24 h, audience choisie, vues et réactions."""
    class Audience(models.TextChoices):
        TOUS = "tous", "Toute la communauté"
        ASSEMBLEE = "assemblee", "Mon assemblée"

    auteur = models.ForeignKey(User, on_delete=models.CASCADE, related_name="stories")
    image = models.ImageField(upload_to="stories/%Y/%m/", blank=True)
    texte = models.CharField(max_length=300, blank=True, default="")
    couleur = models.CharField(max_length=7, default="#3730A3")  # fond d'une story texte
    contenu = models.JSONField(null=True, blank=True)  # contenu partagé (référence structurée)
    audience = models.CharField(max_length=10, choices=Audience.choices, default=Audience.TOUS)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    expire_le = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ("-created_at",)


class StoryVue(models.Model):
    story = models.ForeignKey(Story, on_delete=models.CASCADE, related_name="vues")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    vue_le = models.DateTimeField(auto_now_add=True)
    reaction = models.CharField(max_length=10, blank=True, default="")  # amen | coeur | priere | clap

    class Meta:
        unique_together = [("story", "user")]
