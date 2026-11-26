"""Alliance ID (cahier §8, INN-16) : identifiant permanent, indépendant de l'assemblée et du statut religieux.

- Numéro « ALC-000012845 » dérivé de l'identifiant du compte : permanent, unique, sans séquence à gérer.
- Carte digitale : QR signé (HMAC Django) ne contenant que le numéro et la version de la carte ;
  réémettre la carte (version + 1) révoque toutes les cartes précédentes.
- Rattachement : demande du fidèle, validée par un responsable de l'assemblée, sans recréer le compte."""
from django.conf import settings
from django.core import signing
from django.db import models
from simple_history.models import HistoricalRecords

SEL_CARTE = "alliance-id.carte"
PREFIXE_QR = "ALC1:"


def numero_pour(user_id):
    return f"ALC-{user_id:09d}"


class AllianceId(models.Model):
    class Statut(models.TextChoices):
        ACTIF = "actif", "Active"
        SUSPENDU = "suspendu", "Suspendue"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alliance_id")
    numero = models.CharField(max_length=20, unique=True, editable=False)
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ACTIF)
    version_carte = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Alliance ID"
        verbose_name_plural = "Alliance ID"

    def __str__(self):
        return self.numero

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = numero_pour(self.user_id)
        super().save(*args, **kwargs)

    @classmethod
    def pour(cls, user):
        obj, _ = cls.objects.get_or_create(user=user, defaults={"numero": numero_pour(user.pk)})
        return obj

    def jeton_qr(self):
        """Contenu du QR de la carte : aucune donnée personnelle, seulement le numéro et la version."""
        return PREFIXE_QR + signing.dumps({"n": self.numero, "v": self.version_carte}, salt=SEL_CARTE, compress=True)

    @classmethod
    def verifier(cls, contenu):
        """Renvoie (AllianceId, motif_refus). Motif None = carte valide."""
        contenu = (contenu or "").strip()
        if not contenu.startswith(PREFIXE_QR):
            return None, "Ce QR code n'est pas une carte Alliance ID."
        try:
            data = signing.loads(contenu[len(PREFIXE_QR):], salt=SEL_CARTE)
        except signing.BadSignature:
            return None, "Carte falsifiée ou illisible."
        carte = cls.objects.select_related("user").filter(numero=data.get("n")).first()
        if carte is None:
            return None, "Carte inconnue."
        if data.get("v") != carte.version_carte:
            return carte, "Carte révoquée : une carte plus récente a été émise."
        if carte.statut != cls.Statut.ACTIF or not carte.user.is_active:
            return carte, "Carte suspendue."
        return carte, None


class DemandeRattachement(models.Model):
    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente"
        ACCEPTEE = "acceptee", "Acceptée"
        REFUSEE = "refusee", "Refusée"
        ANNULEE = "annulee", "Annulée"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="demandes_rattachement")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.PROTECT, related_name="demandes_rattachement")
    message = models.CharField(max_length=500, blank=True, default="")
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.EN_ATTENTE, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    traite_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    traite_le = models.DateTimeField(null=True, blank=True)
    motif_refus = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "demande de rattachement"
        verbose_name_plural = "demandes de rattachement"
        constraints = [models.UniqueConstraint(fields=["user"], condition=models.Q(statut="en_attente"),
                                               name="rattachement_une_demande_en_attente")]

    def __str__(self):
        return f"{self.user} → {self.eglise} ({self.get_statut_display()})"


class DecisionDoublon(models.Model):
    """Décision sur une paire de comptes suspectés en double (cahier §8 : doublons, rapprochements).

    « Rapprocher » ne fusionne rien : le compte en double est désactivé et sa carte suspendue, toutes ses données
    sont conservées et la décision est annulable."""
    class Decision(models.TextChoices):
        DISTINCTS = "distincts", "Personnes distinctes"
        RAPPROCHES = "rapproches", "Même personne (doublon désactivé)"

    user_a = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    user_b = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    decision = models.CharField(max_length=12, choices=Decision.choices)
    principal = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="+")
    note = models.CharField(max_length=300, blank=True, default="")
    par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-le",)
        unique_together = [("user_a", "user_b")]
        verbose_name = "décision sur un doublon"
        verbose_name_plural = "décisions sur les doublons"
