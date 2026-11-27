"""Dons depuis l'espace membre web (Paystack), sur le même modèle que l'application.

Parcours : le membre choisit une catégorie et un montant → le serveur initialise la transaction Paystack (clé
secrète côté serveur uniquement) avec un retour vers /portail/espace/dons → au retour, le portail demande la
vérification serveur (montant contrôlé) ; le webhook signé existant reste la source de vérité.
Un don anonyme n'est pas rattaché au compte (comme dans l'application) : sa référence est seulement retenue
dans la session pour afficher le résultat au retour de paiement."""
import logging
from urllib.parse import urlparse

from django.conf import settings
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from abmci.services.paystack import make_reference, ps_initialize, ps_verify, to_base_units
from fidele.models import Donation, DonationCategory

from .membre import EspaceView

logger = logging.getLogger(__name__)

STATUTS = {"pending": "En attente de paiement", "success": "Reçu — merci !", "failed": "Échoué",
           "abandoned": "Abandonné"}
CLE_SESSION = "portail_dons_anonymes"


def url_paystack(url):
    """Seule redirection autorisée : la page de paiement Paystack (https, domaine paystack.com)."""
    try:
        u = urlparse(url or "")
    except ValueError:
        return False
    hote = (u.hostname or "").lower()
    return u.scheme == "https" and (hote == "paystack.com" or hote.endswith(".paystack.com"))


def devises():
    """Franc CFA (XOF) d'abord : devise par défaut en Côte d'Ivoire."""
    return sorted(getattr(settings, "PAYSTACK_ALLOWED_CURRENCIES", None) or {"XOF"}, key=lambda d: (d != "XOF", d))


def presenter(d):
    return {"reference": d.reference, "categorie": d.category.name, "montant": d.amount, "devise": d.currency,
            "statut": d.status, "statut_label": STATUTS.get(d.status, d.status), "anonyme": d.anonymous,
            "created_at": d.created_at, "paye_le": d.paid_at,
            # Reçu PDF : don confirmé et rattaché au compte (jamais pour un don anonyme)
            "recu": f"/api/v2/portail/dons/{d.reference}/recu/" if d.status == "success" and d.user_id else None}


class DonSerializer(serializers.Serializer):
    categorie = serializers.PrimaryKeyRelatedField(
        queryset=DonationCategory.objects.exclude(code="financement-participatif"))
    montant = serializers.IntegerField(min_value=1, max_value=100_000_000)
    devise = serializers.CharField(max_length=3, required=False, default="XOF")
    anonyme = serializers.BooleanField(default=False)

    def validate_devise(self, v):
        v = v.upper()
        if v not in devises():
            raise serializers.ValidationError("Devise non acceptée.")
        return v

    def validate(self, data):
        c = data["categorie"]
        if not (c.min_amount <= data["montant"] <= c.max_amount):
            raise serializers.ValidationError(
                {"montant": [f"Montant entre {c.min_amount:,} et {c.max_amount:,} pour « {c.name} ».".replace(",", " ")]})
        return data


class PaiementIndisponible(Exception):
    pass


def initier_paiement(request, *, categorie, montant, devise, anonyme, retour, source, campagne=None):
    """Initialise la transaction Paystack (clé secrète côté serveur) et enregistre le don en attente.
    Renvoie (référence, URL de paiement paystack.com) ; aucun détail Paystack n'est transmis au client."""
    reference = make_reference("DON")
    metadata = {"source": source, "categorie": categorie.code, **({"campagne": campagne.slug} if campagne else {})}
    try:
        r = ps_initialize(to_base_units(montant), request.user.email or "noreply@example.com", reference, retour, devise,
                          metadata=metadata)
        corps = r.json()
        url = corps["data"]["authorization_url"] if r.status_code in (200, 201) and corps.get("status") else None
    except Exception:  # réseau, JSON inattendu
        logger.exception("Initialisation Paystack impossible (%s)", source)
        url = None
    if not url_paystack(url):
        raise PaiementIndisponible()
    Donation.objects.create(user=None if anonyme else request.user, anonymous=anonyme, category=categorie, amount=montant,
                            currency=devise, reference=reference, authorization_url=url, status="pending",
                            meta={"source": source}, campagne=campagne)
    return reference, url


CATEGORIE_CAMPAGNES = "financement-participatif"  # réservée aux dons rattachés à une campagne


class DonsView(EspaceView):
    throttle_scope = "portail-don"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        mes_dons = Donation.objects.filter(user=request.user).select_related("category").order_by("-created_at")[:50]
        return Response({
            "categories": [{"id": c.pk, "nom": c.name, "minimum": c.min_amount, "maximum": c.max_amount}
                           for c in DonationCategory.objects.exclude(code=CATEGORIE_CAMPAGNES).order_by("name")],
            "devises": devises(),
            "dons": [presenter(d) for d in mes_dons],
            "disponible": bool(getattr(settings, "PAYSTACK_SECRET_KEY", "")),
        })

    def post(self, request):
        if not getattr(settings, "PAYSTACK_SECRET_KEY", ""):
            return Response({"detail": "Le paiement en ligne n'est pas configuré."}, status=503)
        ser = DonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        try:
            reference, url = initier_paiement(request, categorie=v["categorie"], montant=v["montant"], devise=v["devise"],
                                              anonyme=v["anonyme"], retour=request.build_absolute_uri("/portail/espace/dons"),
                                              source="portail")
        except PaiementIndisponible:
            return Response({"detail": "Le service de paiement ne répond pas. Réessayez dans un instant."}, status=502)
        if v["anonyme"]:
            request.session[CLE_SESSION] = (request.session.get(CLE_SESSION, []) + [reference])[-10:]
        return Response({"reference": reference, "authorization_url": url}, status=status.HTTP_201_CREATED)


class VerifierDonView(EspaceView):
    """Vérification serveur au retour de Paystack (le montant payé doit correspondre à l'intention)."""

    def get(self, request, reference):
        don = Donation.objects.filter(reference=reference).select_related("category").first()
        if not don or not (don.user_id == request.user.pk or reference in request.session.get(CLE_SESSION, [])):
            raise NotFound("Don introuvable.")
        if don.status == "pending":
            try:
                r = ps_verify(reference)
                donnees = (r.json() or {}).get("data") or {}
                if (r.status_code == 200 and donnees.get("status") == "success"
                        and str(donnees.get("amount")) == str(to_base_units(don.amount))):
                    don.mark_success()
                    if don.user_id:  # confirmé avant le webhook : le donateur est prévenu une seule fois
                        from api.views import notifier_don_confirme
                        notifier_don_confirme(don)
                elif donnees.get("status") in ("failed", "abandoned"):
                    don.mark_failed(donnees["status"])
            except Exception:
                logger.exception("Vérification Paystack impossible pour %s", reference)
            don.refresh_from_db()
        return Response(presenter(don))
