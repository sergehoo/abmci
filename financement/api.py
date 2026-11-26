"""Financement participatif — API publique (application et portail) et don à une campagne.

Lecture publique (flag « financement » ; aperçu des responsables `finances.view` avant ouverture). Les
montants affichés ne comptent que les paiements confirmés ; aucun nom de donateur n'est exposé."""
from django.conf import settings
from django.db.models import Count, Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.cache import add_never_cache_headers, patch_cache_control
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from dj_rest_auth.jwt_auth import JWTCookieAuthentication
from fidele.models import DonationCategory
from rbac.models import FeatureFlag
from rbac.services import resolve_grants

from .models import Campagne

CATEGORIE = "financement-participatif"


def ouvert():
    return FeatureFlag.objects.filter(code="financement", enabled=True).exists()


def avec_collecte(qs):
    succes = Q(dons__status="success")
    return qs.annotate(collecte=Sum("dons__amount", filter=succes), nb_dons=Count("dons", filter=succes))


def active(c, aujourd_hui=None):
    aujourd_hui = aujourd_hui or timezone.localdate()
    return c.publiee and not c.cloturee and c.debut <= aujourd_hui and (c.fin is None or c.fin >= aujourd_hui)


def presenter(request, c, detail=False):
    collecte = c.collecte or 0
    data = {
        "slug": c.slug, "titre": c.titre, "resume": c.resume, "objectif": c.objectif, "devise": c.devise,
        "collecte": collecte, "dons": c.nb_dons or 0,
        "pourcentage": min(round(collecte * 100 / c.objectif), 999) if c.objectif else 0,
        "debut": c.debut, "fin": c.fin, "active": active(c), "cloturee": c.cloturee,
        "image": request.build_absolute_uri(c.image.url) if c.image else None,
        "eglise": c.eglise.name if c.eglise_id else None,
    }
    if detail:
        justificatifs = list(c.justificatifs.all())
        data.update({
            "description": c.description,
            "utilise": sum(j.montant_utilise or 0 for j in justificatifs),
            "justificatifs": [{"titre": j.titre, "texte": j.texte, "montant_utilise": j.montant_utilise,
                               "fichier": request.build_absolute_uri(j.fichier.url) if j.fichier else None,
                               "date": j.created_at} for j in justificatifs],
        })
    return data


class PublicView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    throttle_scope = "portail-public"

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.apercu = False
        if not ouvert():
            u = request.user
            if not (u.is_authenticated and resolve_grants(u).has("finances.view")):
                raise Http404("Financement participatif non ouvert.")
            self.apercu = True

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["X-Robots-Tag"] = "noindex"
        if response.status_code == 200:
            if getattr(self, "apercu", False):
                add_never_cache_headers(response)
            else:
                patch_cache_control(response, public=True, max_age=120)
        return response

    def campagnes(self):
        return avec_collecte(Campagne.objects.filter(publiee=True).select_related("eglise"))


class CampagnesView(PublicView):
    def get(self, request):
        liste = [presenter(request, c) for c in self.campagnes().order_by("cloturee", "-debut")[:60]]
        liste.sort(key=lambda c: not c["active"])  # campagnes en cours d'abord
        return Response(liste)


class CampagneView(PublicView):
    def get(self, request, slug):
        return Response(presenter(request, get_object_or_404(self.campagnes().prefetch_related("justificatifs"), slug=slug),
                                  detail=True))


class DonSerializer(serializers.Serializer):
    montant = serializers.IntegerField(min_value=1, max_value=100_000_000)
    anonyme = serializers.BooleanField(default=False)


class DonCampagneView(APIView):
    """Don à une campagne : application (JWT, retour vers l'application) ou portail (session + CSRF)."""
    authentication_classes = [SessionAuthentication, JWTCookieAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_scope = "portail-don"

    def post(self, request, slug):
        from portail.dons import CLE_SESSION, PaiementIndisponible, initier_paiement
        if not ouvert() or not getattr(settings, "PAYSTACK_SECRET_KEY", ""):
            return Response({"detail": "Les dons en ligne ne sont pas disponibles pour le moment."}, status=503)
        c = get_object_or_404(Campagne.objects.filter(publiee=True), slug=slug)
        if not active(c):
            return Response({"detail": "Cette campagne n'est plus ouverte aux dons."}, status=400)
        ser = DonSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        categorie = DonationCategory.objects.get(code=CATEGORIE)
        if not categorie.min_amount <= v["montant"] <= categorie.max_amount:
            return Response({"montant": [f"Montant entre {categorie.min_amount} et {categorie.max_amount}."]}, status=400)
        portail = isinstance(request.successful_authenticator, SessionAuthentication)
        retour = request.build_absolute_uri(f"/portail/campagnes/{c.slug}" if portail else "/donations/thanks/")
        try:
            reference, url = initier_paiement(request, categorie=categorie, montant=v["montant"], devise=c.devise,
                                              anonyme=v["anonyme"], retour=retour,
                                              source="portail" if portail else "application", campagne=c)
        except PaiementIndisponible:
            return Response({"detail": "Le service de paiement ne répond pas. Réessayez dans un instant."}, status=502)
        if portail and v["anonyme"]:
            request.session[CLE_SESSION] = (request.session.get(CLE_SESSION, []) + [reference])[-10:]
        return Response({"reference": reference, "authorization_url": url}, status=status.HTTP_201_CREATED)
