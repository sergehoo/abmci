"""Espace membre du portail (vague 1) : connexion par session, carte Alliance ID, invitations digitales.

Toute réponse de cet espace est privée : jamais mise en cache, jamais indexée."""
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from alliance_id.api import _identite
from alliance_id.models import AllianceId
from dj_rest_auth.jwt_auth import JWTCookieAuthentication

from .membre import EspaceView, espaces
from .models import Invitation
from .public import apercu_autorise, evenement_public, evenements_publics, portail_ouvert


def membre(user):
    fidele = getattr(user, "fidele", None)
    return {
        "id": user.pk, "prenom": user.first_name or "", "nom": user.last_name or "", "email": user.email,
        "eglise": {"id": fidele.eglise_id, "nom": fidele.eglise.name} if fidele and fidele.eglise_id else None,
        "espaces": espaces(user),
    }


class IdentifiantsSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


@method_decorator(csrf_protect, name="dispatch")
class ConnexionView(EspaceView):
    """Même compte que l'application mobile (e-mail ou identifiant + mot de passe)."""
    permission_classes = [AllowAny]
    throttle_scope = "portail-login"

    def initial(self, request, *args, **kwargs):
        APIView.initial(self, request, *args, **kwargs)  # l'aperçu se décide après authentification

    def post(self, request):
        ser = IdentifiantsSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        identifiant, password = ser.validated_data["email"].strip(), ser.validated_data["password"]
        user = authenticate(request, email=identifiant, password=password)
        if user is None:
            username = identifiant
            match = get_user_model().objects.filter(email__iexact=identifiant).values_list("username", flat=True)[:2]
            if len(match) == 1:
                username = match[0]
            user = authenticate(request, username=username, password=password)
        if user is None or not user.is_active:
            return Response({"detail": "E-mail ou mot de passe incorrect."}, status=status.HTTP_400_BAD_REQUEST)
        if not portail_ouvert() and not apercu_autorise(user):
            return Response({"detail": "Le portail n'est pas encore ouvert."}, status=status.HTTP_403_FORBIDDEN)
        login(request, user, backend=getattr(user, "backend", None))
        return Response({"membre": membre(user)})


def envoyer_verification(request, user):
    """E-mail de vérification après inscription. allauth ≥ 65.14 a retiré `send_email_confirmation` de son API
    publique : on passe alors par le flux de vérification sur l'adresse principale créée à l'inscription."""
    try:
        from allauth.account.utils import send_email_confirmation
    except ImportError:
        from allauth.account.internal.flows.email_verification import send_verification_email_to_address
        from allauth.account.models import EmailAddress

        adresse = (EmailAddress.objects.filter(user=user, primary=True).first()
                   or EmailAddress.objects.filter(user=user, email__iexact=user.email).first())
        return bool(adresse) and send_verification_email_to_address(request, adresse, signup=True)
    return send_email_confirmation(request, user, signup=True)


@method_decorator(csrf_protect, name="dispatch")
class InscriptionView(EspaceView):
    """Création d'un compte depuis le portail (mêmes règles que l'application) puis e-mail de vérification.
    Le compte n'est pas connecté automatiquement : l'adresse doit d'abord être confirmée."""
    permission_classes = [AllowAny]
    throttle_scope = "portail-login"

    def initial(self, request, *args, **kwargs):
        APIView.initial(self, request, *args, **kwargs)

    def post(self, request):
        from dj_rest_auth.app_settings import api_settings

        if not portail_ouvert():
            return Response({"detail": "Le portail n'est pas encore ouvert."}, status=status.HTTP_403_FORBIDDEN)
        ser = api_settings.REGISTER_SERIALIZER(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        user = ser.save(request)
        envoyer_verification(request._request, user)
        return Response({"detail": "Compte créé. Un e-mail de confirmation vient d'être envoyé à "
                                   f"{user.email} : cliquez sur le lien pour activer votre compte."},
                        status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class MotDePasseOublieView(EspaceView):
    """Envoie le lien de réinitialisation ; réponse identique que le compte existe ou non (pas d'énumération)."""
    permission_classes = [AllowAny]
    throttle_scope = "portail-login"

    def initial(self, request, *args, **kwargs):
        APIView.initial(self, request, *args, **kwargs)

    def post(self, request):
        from dj_rest_auth.app_settings import api_settings

        ser = api_settings.PASSWORD_RESET_SERIALIZER(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response({"detail": "Si un compte correspond à cette adresse, un e-mail de réinitialisation vient "
                                   "d'être envoyé."})


class DeconnexionView(EspaceView):
    def initial(self, request, *args, **kwargs):
        APIView.initial(self, request, *args, **kwargs)

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionMembreView(EspaceView):
    """Toujours 200 : `membre` vaut null hors connexion (pas d'erreur console côté navigateur)."""
    permission_classes = [AllowAny]

    def initial(self, request, *args, **kwargs):
        APIView.initial(self, request, *args, **kwargs)

    def get(self, request):
        return Response({"membre": membre(request.user) if request.user.is_authenticated else None})


class CarteView(EspaceView):
    def get(self, request):
        carte = AllianceId.pour(request.user)
        return Response({**_identite(request, carte), "qr": carte.jeton_qr(), "version": carte.version_carte})


class InvitationSerializer(serializers.Serializer):
    evenement = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    message = serializers.CharField(max_length=280, required=False, allow_blank=True, default="")

    def validate_evenement(self, code):
        if not code:
            return None
        e = evenements_publics().filter(code=code).first()
        if e is None:
            raise serializers.ValidationError("Événement introuvable ou non publié.")
        return e


def mon_invitation(request, inv):
    return {
        "jeton": inv.jeton, "message": inv.message, "vues": inv.vues, "active": inv.active,
        "created_at": inv.created_at, "url": request.build_absolute_uri(f"/portail/i/{inv.jeton}"),
        "evenement": evenement_public(request, inv.evenement) if inv.evenement_id else None,
    }


class InvitationsView(EspaceView):
    """Crée ou liste ses liens d'invitation. Accessible aussi depuis l'application mobile (JWT)."""
    authentication_classes = [SessionAuthentication, JWTCookieAuthentication]
    throttle_scope = "portail-invitation"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        qs = Invitation.objects.filter(auteur=request.user).select_related("evenement__eglise", "evenement__type")
        return Response([mon_invitation(request, i) for i in qs[:50]])

    def post(self, request):
        ser = InvitationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        inv = Invitation.objects.create(auteur=request.user, evenement=ser.validated_data["evenement"],
                                        message=ser.validated_data["message"].strip())
        return Response(mon_invitation(request, inv), status=status.HTTP_201_CREATED)


class InvitationDetailView(EspaceView):
    authentication_classes = [SessionAuthentication, JWTCookieAuthentication]

    def delete(self, request, jeton):
        """Désactive le lien (il cesse de s'afficher) ; les statistiques restent."""
        n = Invitation.objects.filter(auteur=request.user, jeton=jeton, active=True).update(active=False)
        if not n:
            raise NotFound()
        return Response(status=status.HTTP_204_NO_CONTENT)
