"""API v2 de l'administration React (session Django + CSRF, même origine) et service de la PWA.

Coexistence : la console React (servie sous /console/, vers laquelle redirige la racine) partage la session de
l'ancien back-office (Django Templates), désormais sous /back-office/. L'API mobile (JWT) n'est pas modifiée."""
import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.http import FileResponse, Http404, HttpResponse
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import ConsolePermission, flags_for, resolve_grants

from .dashboard import PERIODES, Dashboard
from .navigation import build_navigation


def _initiales(user):
    parts = [p for p in (user.first_name, user.last_name) if p and p.strip()]
    if parts:
        return "".join(p.strip()[0] for p in parts[:2]).upper()
    return (user.username or user.email or "?")[0].upper()


def session_payload(request):
    user = request.user
    grants = resolve_grants(user)
    flags = flags_for(user, grants)
    from fidele.models import Eglise  # import local : évite un cycle au chargement des apps
    scope = grants.eglises_for("dashboard.view")
    eglises = Eglise.objects.all() if scope is None else Eglise.objects.filter(pk__in=scope or [])
    return {
        "user": {
            "id": user.pk,
            "name": user.get_full_name() or user.username,
            "email": user.email,
            "initials": _initiales(user),
            "is_superuser": user.is_superuser,
        },
        "legacy_access": grants.legacy,
        "permissions": grants.as_dict(),
        "national": scope is None and grants.has("dashboard.view"),
        "eglises": [{"id": e.pk, "name": e.name or f"Assemblée {e.pk}"} for e in eglises.order_by("name")],
        "flags": flags,
        "navigation": build_navigation(user, grants, flags),
        "legacy_backoffice_url": reverse("home"),  # /back-office/ : la racine redirige vers la console
    }


class ConsoleAPIView(APIView):
    authentication_classes = [SessionAuthentication]  # CSRF imposé sur les requêtes modifiantes
    permission_classes = [IsAuthenticated, ConsolePermission]


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    """Dépose le cookie csrftoken avant le formulaire de connexion."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"detail": "ok"})


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(max_length=254)
    password = serializers.CharField(max_length=128, trim_whitespace=False)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    throttle_scope = "console-login"

    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        identifiant, password = ser.validated_data["email"].strip(), ser.validated_data["password"]
        user = authenticate(request, email=identifiant, password=password)
        if user is None:
            # Repli : identifiant = nom d'utilisateur, ou e-mail rattaché à un compte (backend Django standard)
            username = identifiant
            match = get_user_model().objects.filter(email__iexact=identifiant).values_list("username", flat=True)[:2]
            if len(match) == 1:
                username = match[0]
            user = authenticate(request, username=username, password=password)
        if user is None:
            return Response({"detail": "Identifiants invalides."}, status=status.HTTP_400_BAD_REQUEST)
        if resolve_grants(user).is_empty:
            return Response({"detail": "Ce compte n'a pas accès à l'administration."},
                            status=status.HTTP_403_FORBIDDEN)
        login(request, user, backend=getattr(user, "backend", None))
        return Response(session_payload(request))


class LogoutView(ConsoleAPIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionView(ConsoleAPIView):
    def get(self, request):
        return Response(session_payload(request))


class DashboardView(ConsoleAPIView):
    required_permission = "dashboard.view"

    def get(self, request):
        grants = request.grants
        try:
            periode = int(request.query_params.get("periode", 30))
            eglise = request.query_params.get("eglise")
            eglise = int(eglise) if eglise not in (None, "") else None
            departement = request.query_params.get("departement")
            departement = int(departement) if departement not in (None, "") else None
        except ValueError:
            return Response({"detail": "Filtres invalides."}, status=status.HTTP_400_BAD_REQUEST)
        if periode not in PERIODES:
            return Response({"detail": f"Période autorisée : {', '.join(map(str, PERIODES))} jours."},
                            status=status.HTTP_400_BAD_REQUEST)
        if eglise is not None and not grants.has("dashboard.view", eglise):
            return Response({"detail": "Assemblée hors de votre périmètre."}, status=status.HTTP_403_FORBIDDEN)
        from abmci.access import is_backoffice_user
        board = Dashboard(grants, periode, eglise, departement, legacy_links=is_backoffice_user(request.user))
        return Response(board.as_dict())


class FlagsView(APIView):
    """Feature flags effectifs de l'utilisateur connecté (mobile JWT ou console) : paramétrage distant."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(flags_for(request.user))


# ---- PWA ---------------------------------------------------------------------------------------
CSP = ("default-src 'self'; img-src 'self' data: blob: https:; style-src 'self' 'unsafe-inline'; "
       "font-src 'self' data:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def _dist():
    return Path(getattr(settings, "CONSOLE_DIST_DIR", settings.BASE_DIR / "console-web" / "dist")).resolve()


def console_spa(request, path=""):
    """Sert les fichiers de la build Vite ; toute autre route renvoie index.html (routage côté client)."""
    dist = _dist()
    index = dist / "index.html"
    if not index.is_file():
        return HttpResponse("Console non construite : lancer « npm run build » dans console-web/.",
                            status=503, content_type="text/plain; charset=utf-8")
    if path:
        fichier = (dist / path).resolve()
        if dist not in fichier.parents:
            raise Http404()
        if fichier.is_file():
            ctype, _ = mimetypes.guess_type(str(fichier))
            if fichier.suffix == ".webmanifest":
                ctype = "application/manifest+json"
            resp = FileResponse(open(fichier, "rb"), content_type=ctype or "application/octet-stream")
            if "/assets/" in f"/{path}":
                resp["Cache-Control"] = "public, max-age=31536000, immutable"  # fichiers versionnés par Vite
            elif fichier.name in ("sw.js", "registerSW.js", "manifest.webmanifest"):
                add_never_cache_headers(resp)  # mise à jour de la PWA détectée sans délai
            return resp
        if "." in Path(path).name:
            raise Http404()  # fichier statique absent : pas de repli sur index.html
    resp = HttpResponse(index.read_bytes(), content_type="text/html; charset=utf-8")
    resp["Content-Security-Policy"] = CSP
    resp["X-Frame-Options"] = "DENY"
    resp["Referrer-Policy"] = "same-origin"
    resp["X-Robots-Tag"] = "noindex, nofollow"  # administration : jamais indexée
    add_never_cache_headers(resp)
    return resp
