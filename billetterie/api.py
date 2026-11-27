"""Billetterie (INN-14) — application (JWT) et portail (session) : billets d'un événement, commande
(gratuite ou Paystack), vérification serveur au retour, portefeuille « Mes billets » et PDF. Flag « billetterie »."""
from django.conf import settings
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

from abmci.services.acces import VueModule
from abmci.services.paystack import ps_initialize, to_base_units
from event.models import Evenement

from . import services
from .models import Billet, CategorieBillet, Commande
from .pdf import billets_pdf

C = Commande.Statut


class Base(VueModule):
    flag = "billetterie"
    permission_apercu = "evenements.view"
    message_ferme = "La billetterie n'est pas encore ouverte."


def evenement_visible(request, code):
    """Événement publié sur le portail, ou (avec un compte) tout événement disposant de billets."""
    qs = Evenement.objects.select_related("eglise")
    if not request.user.is_authenticated:
        qs = qs.filter(Q(public=True) | Q(parent__public=True))
    return get_object_or_404(qs.filter(categories_billets__active=True).distinct(), code=code)


def categorie_data(cat, maintenant):
    restantes = max(cat.quota - services.places_prises(cat.pk), 0)
    return {"id": cat.pk, "nom": cat.nom, "description": cat.description, "prix": cat.prix, "devise": cat.devise,
            "gratuit": cat.prix == 0, "restantes": restantes, "complet": restantes == 0,
            "en_vente": services.en_vente(cat, maintenant), "max_par_commande": min(cat.max_par_commande, restantes),
            "vente_debut": cat.vente_debut, "vente_fin": cat.vente_fin}


def billet_data(b):
    utilisable = b.statut == Billet.Statut.VALIDE
    return {"code": b.code, "categorie": b.categorie.nom, "statut": b.statut, "statut_label": b.get_statut_display(),
            "titulaire": b.titulaire, "qr": services.qr_billet(b) if utilisable else None, "scanne_le": b.scanne_le}


def commande_data(c, avec_billets=True):
    e = c.evenement
    data = {"reference": c.reference, "statut": c.statut, "statut_label": c.get_statut_display(), "montant": c.montant,
            "devise": c.devise, "created_at": c.created_at, "expire_le": c.expire_le if c.statut == C.EN_ATTENTE else None,
            "payee_le": c.payee_le, "rembourse_le": c.rembourse_le,
            "evenement": {"code": e.code, "titre": e.titre, "debut": e.date_debut, "fin": e.date_fin, "lieu": e.lieu,
                          "eglise": e.eglise.name if e.eglise_id else None},
            "authorization_url": c.authorization_url if c.statut == C.EN_ATTENTE else None,
            "annulable": (c.statut == C.EN_ATTENTE) or (c.statut == C.CONFIRMEE and e.date_debut > timezone.now())}
    if avec_billets:
        data["billets"] = [billet_data(b) for b in c.billets.all()]
    return data


class EvenementBilletsView(Base):
    public = True

    def get(self, request, code):
        e = evenement_visible(request, code)
        maintenant = timezone.now()
        cats = CategorieBillet.objects.filter(evenement=e, active=True).select_related("evenement")
        return Response({"evenement": {"code": e.code, "titre": e.titre, "debut": e.date_debut, "fin": e.date_fin,
                                       "lieu": e.lieu, "eglise": e.eglise.name if e.eglise_id else None},
                         "categories": [categorie_data(c, maintenant) for c in cats],
                         "paiement_disponible": bool(getattr(settings, "PAYSTACK_SECRET_KEY", "")),
                         "duree_reservation_minutes": int(services.DUREE_RESERVATION.total_seconds() // 60)})


class LigneSerializer(serializers.Serializer):
    categorie = serializers.IntegerField()
    quantite = serializers.IntegerField(min_value=1, max_value=50)


class CommandeSerializer(serializers.Serializer):
    lignes = LigneSerializer(many=True, allow_empty=False, max_length=10)
    titulaire = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")


class CommanderView(Base):
    ecritures_limitees = "portail-don"

    def post(self, request, code):
        e = evenement_visible(request, code)
        ser = CommandeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        lignes = {}
        for ligne in ser.validated_data["lignes"]:
            lignes[ligne["categorie"]] = lignes.get(ligne["categorie"], 0) + ligne["quantite"]
        portail = isinstance(request.successful_authenticator, SessionAuthentication)
        payant = CategorieBillet.objects.filter(evenement=e, pk__in=lignes, prix__gt=0).exists()
        if payant and not getattr(settings, "PAYSTACK_SECRET_KEY", ""):
            return Response({"detail": "Le paiement en ligne n'est pas configuré."}, status=503)
        try:
            c = services.reserver(request.user, e, lignes, ser.validated_data["titulaire"],
                                  source="portail" if portail else "application")
        except services.Refus as r:
            return Response({"detail": r.message}, status=r.statut)
        if c.statut == C.EN_ATTENTE:
            from portail.dons import url_paystack
            retour = request.build_absolute_uri("/portail/espace/billets" if portail else "/billetterie/retour/")
            try:
                rep = ps_initialize(to_base_units(c.montant), request.user.email or "noreply@example.com", c.reference,
                                    retour, c.devise, metadata={"source": c.source, "evenement": e.code,
                                                                "type": "billetterie"})
                corps = rep.json()
                url = corps["data"]["authorization_url"] if rep.status_code in (200, 201) and corps.get("status") else None
            except Exception:
                services.logger.exception("Billetterie : initialisation Paystack impossible")
                url = None
            if not url_paystack(url):
                services.liberer(c.reference, C.ECHOUEE, "initialisation", "paystack indisponible")
                return Response({"detail": "Le service de paiement ne répond pas. Réessayez dans un instant."},
                                status=502)
            Commande.objects.filter(pk=c.pk).update(authorization_url=url)
        c = Commande.objects.select_related("evenement__eglise").prefetch_related("billets__categorie").get(pk=c.pk)
        return Response(commande_data(c), status=status.HTTP_201_CREATED)


def mes_commandes(user):
    return (Commande.objects.filter(user=user).select_related("evenement__eglise")
            .prefetch_related("billets__categorie"))


class MesBilletsView(Base):
    """Portefeuille : billets à venir d'abord, puis l'historique des commandes."""

    def get(self, request):
        maintenant = timezone.now()
        commandes = list(mes_commandes(request.user).order_by("-created_at")[:100])
        a_venir = [c for c in commandes if c.statut in (C.PAYEE, C.CONFIRMEE) and c.evenement.date_fin >= maintenant]
        a_venir.sort(key=lambda c: c.evenement.date_debut)
        return Response({"a_venir": [commande_data(c) for c in a_venir],
                         "historique": [commande_data(c) for c in commandes if c not in a_venir]})


class CommandeView(Base):
    def get(self, request, reference):
        """Retour de paiement : vérification serveur si la commande est encore en attente."""
        c = get_object_or_404(Commande, reference=reference, user=request.user)
        if c.statut == C.EN_ATTENTE:
            services.verifier(reference, origine="retour")
        return Response(commande_data(mes_commandes(request.user).get(pk=c.pk)))

    def delete(self, request, reference):
        c = get_object_or_404(Commande, reference=reference, user=request.user)
        if c.statut == C.EN_ATTENTE:
            services.liberer(reference, C.ANNULEE, "titulaire")
        else:
            try:
                services.annuler_gratuite(c)
            except services.Refus as r:
                return Response({"detail": r.message}, status=r.statut)
        return Response(commande_data(mes_commandes(request.user).get(pk=c.pk)))


class BilletsPdfView(Base):
    def get(self, request, reference):
        c = get_object_or_404(mes_commandes(request.user), reference=reference)
        billets = [b for b in c.billets.all() if b.statut == Billet.Statut.VALIDE]
        if not billets:
            raise Http404("Aucun billet valide dans cette commande.")
        return billets_pdf(c, billets)


class RetourPaiementView(APIView):
    """Page de retour Paystack pour l'application : aucune donnée, invite à revenir dans l'application."""
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        html = ("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
                "content=\"width=device-width,initial-scale=1\"><meta name=\"robots\" content=\"noindex,nofollow\">"
                "<title>Paiement transmis — ABMCI</title><style>body{font-family:system-ui,sans-serif;max-width:32rem;"
                "margin:3rem auto;padding:0 1rem;line-height:1.6;color:#0f172a}h1{color:#3730a3}</style></head><body>"
                "<h1>Paiement transmis</h1><p>Revenez dans l'application Alliance Connect : vos billets apparaissent "
                "dans « Mes billets » dès la confirmation du paiement.</p></body></html>")
        resp = HttpResponse(html, content_type="text/html; charset=utf-8")
        resp["Cache-Control"] = "no-store"
        resp["X-Robots-Tag"] = "noindex, nofollow"
        resp["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
        return resp
