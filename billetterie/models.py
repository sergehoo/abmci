"""Billetterie (INN-14) : catégories de billets (gratuites ou payantes), quotas, réservation temporaire,
paiement Paystack (webhook signé + vérification serveur, idempotents), billets PDF à QR signé, contrôle
d'accès anti-double scan, remboursements et rapprochement."""
from django.conf import settings
from django.db import models


class CategorieBillet(models.Model):
    evenement = models.ForeignKey("event.Evenement", on_delete=models.CASCADE, related_name="categories_billets")
    nom = models.CharField(max_length=80)
    description = models.CharField(max_length=300, blank=True, default="")
    prix = models.PositiveIntegerField(default=0, help_text="0 : gratuit")
    devise = models.CharField(max_length=3, default="XOF")
    quota = models.PositiveIntegerField()
    max_par_commande = models.PositiveSmallIntegerField(default=10)
    vente_debut = models.DateTimeField(null=True, blank=True)
    vente_fin = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["prix", "pk"]

    def __str__(self):
        return f"{self.nom} — {self.evenement}"


class Commande(models.Model):
    class Statut(models.TextChoices):
        EN_ATTENTE = "en_attente", "En attente de paiement"
        PAYEE = "payee", "Payée"
        CONFIRMEE = "confirmee", "Confirmée (gratuite)"
        EXPIREE = "expiree", "Expirée"
        ECHOUEE = "echouee", "Paiement échoué"
        ANNULEE = "annulee", "Annulée"
        A_REMBOURSER = "a_rembourser", "Payée hors délai — à rembourser"
        REMBOURSEE = "remboursee", "Remboursée"

    reference = models.CharField(max_length=40, unique=True)
    # SET_NULL : la suppression d'un compte conserve la commande (comptabilité, rapprochement Paystack) sans lien personnel
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                             related_name="commandes_billets")
    evenement = models.ForeignKey("event.Evenement", on_delete=models.PROTECT, related_name="commandes_billets")
    statut = models.CharField(max_length=13, choices=Statut.choices, default=Statut.EN_ATTENTE, db_index=True)
    montant = models.PositiveIntegerField(default=0)
    devise = models.CharField(max_length=3, default="XOF")
    authorization_url = models.URLField(blank=True, default="")
    expire_le = models.DateTimeField(null=True, blank=True, db_index=True)
    payee_le = models.DateTimeField(null=True, blank=True)
    rembourse_le = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=12, default="portail")
    journal = models.JSONField(default=list, blank=True, help_text="Événements de paiement (rapprochement)")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Billet(models.Model):
    class Statut(models.TextChoices):
        RESERVE = "reserve", "Réservé"
        VALIDE = "valide", "Valide"
        UTILISE = "utilise", "Utilisé"
        ANNULE = "annule", "Annulé"

    OCCUPENT = (Statut.RESERVE, Statut.VALIDE, Statut.UTILISE)  # comptent dans le quota

    commande = models.ForeignKey(Commande, on_delete=models.CASCADE, related_name="billets")
    categorie = models.ForeignKey(CategorieBillet, on_delete=models.PROTECT, related_name="billets")
    code = models.CharField(max_length=16, unique=True)
    titulaire = models.CharField(max_length=160, blank=True, default="")
    statut = models.CharField(max_length=8, choices=Statut.choices, default=Statut.RESERVE, db_index=True)
    scanne_le = models.DateTimeField(null=True, blank=True)
    scanne_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]


class Scan(models.Model):
    """Journal des contrôles (y compris les tentatives refusées : anti-fraude)."""
    billet = models.ForeignKey(Billet, on_delete=models.SET_NULL, null=True, blank=True, related_name="scans")
    controleur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    resultat = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)
