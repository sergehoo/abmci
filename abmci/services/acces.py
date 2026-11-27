"""Socle des modules ouverts aux fidèles et aux non-fidèles (Emploi, Business, Billetterie).

Une même vue sert l'application (JWT) et le portail web (session Django + CSRF) : mêmes règles, mêmes
feature flags. Avant l'ouverture d'un module, ses responsables (`permission_apercu`) le prévisualisent ;
les lectures publiques (`public = True`) sont accessibles sans compte."""
from django.http import Http404
from django.utils.cache import add_never_cache_headers, patch_cache_control
from dj_rest_auth.jwt_auth import JWTCookieAuthentication
from rest_framework.authentication import SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from rbac.services import flags_for, resolve_grants

AUTH_MIXTE = [SessionAuthentication, JWTCookieAuthentication]


class Pagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 50


def nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


def entier(valeur, defaut=None, mini=None, maxi=None):
    try:
        v = int(valeur)
    except (TypeError, ValueError):
        return defaut
    if (mini is not None and v < mini) or (maxi is not None and v > maxi):
        return defaut
    return v


class VueModule(APIView):
    authentication_classes = AUTH_MIXTE
    permission_classes = [IsAuthenticated]
    flag = None
    permission_apercu = None
    message_ferme = "Ce service n'est pas encore ouvert."
    public = False          # lecture (GET) sans compte
    ecritures_limitees = None  # portée de limitation appliquée aux seules écritures

    def get_permissions(self):
        if self.public and self.request.method == "GET":
            return [AllowAny()]
        return super().get_permissions()

    def get_throttles(self):
        if self.ecritures_limitees and self.request.method not in ("GET", "HEAD", "OPTIONS"):
            self.throttle_scope = self.ecritures_limitees
            return super().get_throttles()
        return []

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.apercu = False
        if not flags_for(request.user).get(self.flag):
            u = request.user
            if not (u.is_authenticated and self.permission_apercu and resolve_grants(u).has(self.permission_apercu)):
                raise Http404(self.message_ferme)
            self.apercu = True

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["X-Robots-Tag"] = "noindex"
        anonyme = not getattr(getattr(request, "user", None), "is_authenticated", False)
        if (self.public and request.method == "GET" and response.status_code == 200 and anonyme
                and not getattr(self, "apercu", False)):
            patch_cache_control(response, public=True, max_age=120)
        else:
            add_never_cache_headers(response)
        return response


def ouvert_au_public(code):
    """Module ouvert à tous (flag actif sans restriction d'assemblée) : pages publiques, plan du site."""
    from rbac.models import FeatureFlag
    return FeatureFlag.objects.filter(code=code, enabled=True, eglises__isnull=True).exists()
