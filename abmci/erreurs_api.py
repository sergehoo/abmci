"""Erreurs de l'API présentées proprement : jamais de page HTML, d'exception brute ni de trace aux utilisateurs.

- `gestionnaire` (DRF EXCEPTION_HANDLER) : erreurs connues de DRF inchangées ; écriture de fichier impossible
  (droits du stockage, disque plein) → 503 explicite ; toute autre exception → 500 JSON avec une référence courte,
  la trace complète restant dans les journaux du serveur (recherchable par cette référence).
- `erreur_serveur` (handler500 Django) : JSON pour /api/, page standard ailleurs.
"""
import errno
import logging
import uuid

from django.http import JsonResponse
from django.views.defaults import server_error
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

logger = logging.getLogger("abmci.api")

MESSAGE_500 = "Une erreur est survenue de notre côté. Réessayez dans un instant."
MESSAGE_STOCKAGE = "Le fichier n'a pas pu être enregistré pour le moment. Réessayez plus tard."


def _reference():
    return uuid.uuid4().hex[:10]


def gestionnaire(exc, context):
    reponse = exception_handler(exc, context)
    if reponse is not None:
        return reponse
    requete = context.get("request")
    chemin = getattr(requete, "path", "?")
    ref = _reference()
    set_rollback()  # aucune écriture partielle (ex. prénom enregistré mais photo perdue)
    if isinstance(exc, OSError) and exc.errno in (errno.EACCES, errno.EPERM, errno.ENOSPC, errno.EROFS, errno.EDQUOT):
        logger.exception("Stockage : écriture impossible [%s] %s (%s)", ref, chemin, exc.__class__.__name__)
        return Response({"detail": MESSAGE_STOCKAGE, "reference": ref}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    logger.exception("Erreur interne API [%s] %s", ref, chemin)
    return Response({"detail": MESSAGE_500, "reference": ref}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def erreur_serveur(request, *args, **kwargs):
    if request.path.startswith("/api/"):
        return JsonResponse({"detail": MESSAGE_500}, status=500)
    return server_error(request, *args, **kwargs)
