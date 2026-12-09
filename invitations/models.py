"""Invitations et mobilisation autour des événements.

- Une campagne par événement (ciblage, message, versets, mode d'envoi, surcharges des rappels).
- Une invitation par destinataire et par campagne : un membre (fidèle) ou un invité externe sans compte
  (contact dédupliqué par e-mail), déduplication par contraintes d'unicité.
- Lien personnel des externes : jeton signé (aucun secret stocké), révocable (version) et expirant.
- Le journal des envois sert aussi de planning : chaque notification prévue a une clé unique par invitation
  (idempotence), une date prévue (reportée hors plage silencieuse), un statut et le résultat FCM.
"""
from datetime import time

from django.conf import settings
from django.db import models
from django.utils import timezone


def _relances_defaut():
    return [1, 3]  # jours après l'envoi, tant qu'il n'y a pas de réponse


def _rappels_defaut():
    return [7 * 1440, 3 * 1440, 1440, 180, 30]  # minutes avant le début : J-7, J-3, J-1, H-3, H-30


def _peut_etre_defaut():
    return [2]  # jours après la réponse « peut-être »


class ParametresMobilisation(models.Model):
    """Paramétrage général (une seule ligne) ; chaque campagne peut surcharger les rappels."""
    relances_sans_reponse = models.JSONField("relances sans réponse (jours après l'envoi)", default=_relances_defaut)
    rappels_acceptes = models.JSONField("rappels après acceptation (minutes avant le début)", default=_rappels_defaut)
    relances_peut_etre = models.JSONField("relances « peut-être » (jours après la réponse)", default=_peut_etre_defaut)
    remerciement = models.BooleanField("remerciement après l'événement", default=True)
    delai_remerciement_h = models.PositiveSmallIntegerField("remerciement (heures après la fin)", default=2)
    silence_debut = models.TimeField("début de la plage silencieuse", default=time(21, 30))
    silence_fin = models.TimeField("fin de la plage silencieuse", default=time(7, 0))
    max_par_jour = models.PositiveSmallIntegerField("rappels maximum par personne et par jour", default=3)
    modifie_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "paramètres de mobilisation"

    @classmethod
    def courant(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class PreferencesInvitations(models.Model):
    """Consentement et préférences du membre (l'invitation reste toujours visible dans l'application)."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="preferences_invitations")
    notifications = models.BooleanField("notifications d'invitation", default=True)
    rappels = models.BooleanField("rappels et relances", default=True)
    silence_debut = models.TimeField(null=True, blank=True, help_text="Vide : plage générale")
    silence_fin = models.TimeField(null=True, blank=True)
    max_par_jour = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Vide : valeur générale")
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def de(cls, user_id):
        return cls.objects.filter(user_id=user_id).first() or cls(user_id=user_id)


class ModeleMessage(models.Model):
    """Modèle de message ecclésiastique : {prenom}, {evenement}, {date}, {heure}, {lieu}, {assemblee},
    {organisateur} sont remplacés pour chaque invité."""

    class Categorie(models.TextChoices):
        CULTE = "culte", "Culte"
        CONFERENCE = "conference", "Conférence / convention"
        PRIERE = "priere", "Prière / jeûne"
        CELEBRATION = "celebration", "Célébration"
        FORMATION = "formation", "Formation"
        EVANGELISATION = "evangelisation", "Évangélisation"
        AUTRE = "autre", "Autre"

    nom = models.CharField(max_length=120)
    categorie = models.CharField(max_length=16, choices=Categorie.choices, default=Categorie.AUTRE)
    titre = models.CharField(max_length=160, default="Invitation · {evenement}")
    corps = models.TextField()
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True, related_name="+",
                               help_text="Vide : modèle national")
    actif = models.BooleanField(default=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("categorie", "nom")


class InviteExterne(models.Model):
    """Invité sans compte ni application ; rattaché à un compte après inscription et vérification de l'e-mail."""
    prenom = models.CharField(max_length=80, blank=True, default="")
    nom = models.CharField(max_length=80, blank=True, default="")
    email = models.EmailField(unique=True)
    telephone = models.CharField(max_length=30, blank=True, default="")
    organisation = models.CharField(max_length=120, blank=True, default="")
    desinscrit_le = models.DateTimeField("ne souhaite plus recevoir d'e-mails", null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="invitations_externes", help_text="Compte rattaché (e-mail vérifié)")
    rattache_le = models.DateTimeField(null=True, blank=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    @property
    def nom_complet(self):
        return " ".join(p for p in (self.prenom, self.nom) if p) or self.email


class CampagneInvitation(models.Model):
    class Acces(models.TextChoices):
        PUBLIC = "public", "Événement ouvert (invitation en plus)"
        INVITATION = "invitation", "Sur invitation uniquement"

    class Envoi(models.TextChoices):
        PUBLICATION = "publication", "À la publication de l'événement"
        IMMEDIAT = "immediat", "Immédiat"
        PROGRAMME = "programme", "Programmé"

    class Statut(models.TextChoices):
        BROUILLON = "brouillon", "Brouillon"
        VALIDEE = "validee", "Validée, en attente d'envoi"
        ENVOYEE = "envoyee", "Envoyée"
        ANNULEE = "annulee", "Annulée"

    evenement = models.OneToOneField("event.Evenement", on_delete=models.CASCADE, related_name="campagne_invitation")
    acces = models.CharField(max_length=10, choices=Acces.choices, default=Acces.PUBLIC)
    envoi = models.CharField(max_length=12, choices=Envoi.choices, default=Envoi.IMMEDIAT)
    envoi_le = models.DateTimeField("envoi programmé le", null=True, blank=True)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.BROUILLON, db_index=True)
    organisateur = models.CharField(max_length=120, blank=True, default="")
    modele = models.ForeignKey(ModeleMessage, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    titre = models.CharField("titre de la notification", max_length=160, blank=True, default="")
    message = models.TextField("message / exhortation", blank=True, default="")
    exhortation_ia = models.BooleanField("exhortation proposée par l'IA", default=False)
    versets = models.JSONField(default=list, blank=True, help_text="Passages retenus : référence, clé, texte vérifié")
    partage_autorise = models.BooleanField(default=True)
    # Surcharges de l'événement (vide : paramètres généraux)
    relances_sans_reponse = models.JSONField(null=True, blank=True)
    rappels_acceptes = models.JSONField(null=True, blank=True)
    relances_peut_etre = models.JSONField(null=True, blank=True)
    remerciement = models.BooleanField(null=True, blank=True)
    message_remerciement = models.TextField(blank=True, default="")
    lien_medias = models.URLField(blank=True, default="")
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    envoyee_le = models.DateTimeField(null=True, blank=True)
    annulee_le = models.DateTimeField(null=True, blank=True)
    remerciement_planifie = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def reglage(self, nom):
        """Valeur de la campagne, sinon paramètre général."""
        valeur = getattr(self, nom)
        return getattr(ParametresMobilisation.courant(), nom) if valeur is None else valeur


class CibleInvitation(models.Model):
    class Type(models.TextChoices):
        INDIVIDU = "individu", "Personne"
        GROUPE = "groupe", "Groupe"
        DEPARTEMENT = "departement", "Département"
        ASSEMBLEE = "assemblee", "Assemblée"
        COMMUNAUTE = "communaute", "Toute la communauté"
        EXTERNE = "externe", "Invité externe"

    campagne = models.ForeignKey(CampagneInvitation, on_delete=models.CASCADE, related_name="cibles")
    type = models.CharField(max_length=12, choices=Type.choices)
    objet_id = models.PositiveIntegerField(null=True, blank=True)
    libelle = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["campagne", "type", "objet_id"], name="uniq_cible_campagne"),
                       models.UniqueConstraint(fields=["campagne", "type"], condition=models.Q(objet_id__isnull=True),
                                               name="uniq_cible_communaute")]


class Invitation(models.Model):
    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente"
        ACCEPTEE = "acceptee", "Acceptée"
        PEUT_ETRE = "peut_etre", "Peut-être"
        DECLINEE = "declinee", "Déclinée"
        ANNULEE = "annulee", "Annulée"

    campagne = models.ForeignKey(CampagneInvitation, on_delete=models.CASCADE, related_name="invitations")
    evenement = models.ForeignKey("event.Evenement", on_delete=models.CASCADE, related_name="invitations")
    fidele = models.ForeignKey("fidele.Fidele", on_delete=models.CASCADE, null=True, blank=True,
                               related_name="invitations")
    externe = models.ForeignKey(InviteExterne, on_delete=models.CASCADE, null=True, blank=True,
                                related_name="invitations")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.EN_ATTENTE, db_index=True)
    origines = models.JSONField(default=list, blank=True, help_text="Cibles ayant conduit à l'invitation")
    jeton_version = models.PositiveSmallIntegerField(default=1, help_text="Incrémentée pour révoquer le lien")
    lien_actif = models.BooleanField(default=True)
    rappels_actifs = models.BooleanField(default=True, help_text="Faux : rappels refusés par l'invité")
    envoyee_le = models.DateTimeField(null=True, blank=True)
    vue_le = models.DateTimeField(null=True, blank=True)
    repondu_le = models.DateTimeField(null=True, blank=True)
    reponses = models.PositiveSmallIntegerField("nombre de réponses", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["campagne", "fidele"], condition=models.Q(fidele__isnull=False),
                                    name="uniq_invitation_fidele"),
            models.UniqueConstraint(fields=["campagne", "externe"], condition=models.Q(externe__isnull=False),
                                    name="uniq_invitation_externe"),
            models.CheckConstraint(condition=models.Q(fidele__isnull=False) | models.Q(externe__isnull=False),
                                   name="invitation_destinataire"),
        ]
        indexes = [models.Index(fields=["evenement", "statut"]), models.Index(fields=["fidele", "statut"])]

    @property
    def active(self):
        return self.statut != self.Statut.ANNULEE and self.envoyee_le is not None

    @property
    def est_externe(self):
        return self.fidele_id is None

    @property
    def user_id_destinataire(self):
        return self.fidele.user_id if self.fidele_id else (self.externe.user_id if self.externe_id else None)


class PresenceExterne(models.Model):
    """Présence effective d'un invité sans compte (pass scanné à l'accueil, QR + lien personnel ou code e-mail)."""

    class Methode(models.TextChoices):
        PASS = "pass", "Pass scanné à l'accueil"
        WEB_INVITATION = "web_invitation", "QR de l'événement + lien personnel"
        WEB_OTP = "web_otp", "QR de l'événement + code e-mail"
        CONSOLE = "console", "Saisie à l'accueil"

    evenement = models.ForeignKey("event.Evenement", on_delete=models.CASCADE, related_name="presences_externes")
    externe = models.ForeignKey(InviteExterne, on_delete=models.CASCADE, related_name="presences")
    invitation = models.ForeignKey(Invitation, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    methode = models.CharField(max_length=16, choices=Methode.choices)
    pointe_le = models.DateTimeField(default=timezone.now)
    pointe_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["evenement", "externe"], name="uniq_presence_externe")]


class EnvoiInvitation(models.Model):
    class Type(models.TextChoices):
        INVITATION = "invitation", "Invitation"
        RELANCE = "relance", "Relance sans réponse"
        PEUT_ETRE = "peut_etre", "Relance « peut-être »"
        RAPPEL = "rappel", "Rappel avant l'événement"
        MODIFICATION = "modification", "Modification de l'événement"
        ANNULATION = "annulation", "Annulation"
        REMERCIEMENT = "remerciement", "Remerciement"
        RELANCE_MANUELLE = "manuelle", "Relance manuelle"

    class Statut(models.TextChoices):
        PREVU = "prevu", "Prévu"
        ENVOYE = "envoye", "Envoyé"
        ECHEC = "echec", "Échec"
        IGNORE = "ignore", "Non envoyé"

    class Canal(models.TextChoices):
        PUSH = "push", "Notification (application)"
        EMAIL = "email", "E-mail"

    invitation = models.ForeignKey(Invitation, on_delete=models.CASCADE, related_name="envois")
    type = models.CharField(max_length=12, choices=Type.choices)
    canal = models.CharField(max_length=5, choices=Canal.choices, default=Canal.PUSH)
    cle = models.CharField(max_length=80, help_text="Clé d'idempotence (unique par invitation)")
    prevu_le = models.DateTimeField(db_index=True)
    envoye_le = models.DateTimeField(null=True, blank=True)
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.PREVU, db_index=True)
    motif = models.CharField(max_length=120, blank=True, default="")
    tentatives = models.PositiveSmallIntegerField(default=0)
    details = models.JSONField(default=dict, blank=True)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["invitation", "cle"], name="uniq_envoi_cle")]
        indexes = [models.Index(fields=["statut", "prevu_le"])]
