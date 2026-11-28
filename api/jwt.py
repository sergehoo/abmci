"""Rafraîchissement des jetons avec contrôle de révocation.

Avec CHECK_REVOKE_TOKEN, l'API refuse un jeton d'accès émis avant un changement de mot de passe (empreinte du mot
de passe dans le jeton). Le rafraîchissement de dj-rest-auth ne fait pas ce contrôle : il émettait un nouvel accès
portant l'ancienne empreinte, aussitôt refusé, et l'application tournait en boucle sur « The user's password has
been changed. ». Ici le refresh est refusé (401) : l'application (publiée comme nouvelle) efface la session et
affiche la connexion. Concerne aussi les jetons émis avant l'activation du contrôle (reconnexion unique)."""
from django.contrib.auth import get_user_model
from dj_rest_auth.jwt_auth import CookieTokenRefreshSerializer, get_refresh_view
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password


class RefreshAvecRevocationSerializer(CookieTokenRefreshSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        if api_settings.CHECK_REVOKE_TOKEN:
            jeton = RefreshToken(attrs["refresh"], verify=False)  # déjà vérifié par super().validate
            user = get_user_model().objects.filter(
                **{api_settings.USER_ID_FIELD: jeton.get(api_settings.USER_ID_CLAIM)}).first()
            if user is None or jeton.get(api_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(user.password):
                raise InvalidToken("Session expirée : veuillez vous reconnecter.")
        return data


class RefreshAvecRevocationView(get_refresh_view()):
    serializer_class = RefreshAvecRevocationSerializer
