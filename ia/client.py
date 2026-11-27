"""Accès à Claude (API Anthropic, SDK officiel) : configuration, quotas, appel, journal de consommation.

- Clé lue dans l'environnement (ANTHROPIC_API_KEY) : jamais journalisée ni renvoyée.
- Modèle par défaut claude-opus-5-5, raisonnement adaptatif (toujours actif sur ce modèle), effort explicite.
- Repli serveur en cas de refus du modèle (« fallbacks: default »), refus final traité proprement.
- Chaque appel journalise les jetons consommés (aucun contenu) ; quotas quotidiens par personne et fonction."""
import logging

import anthropic
from django.conf import settings
from django.utils import timezone

from .models import Utilisation

logger = logging.getLogger(__name__)
BETA_REPLI = "server-side-fallback-2026-07-01"


class IAIndisponible(Exception):
    def __init__(self, message, statut=503):
        super().__init__(message)
        self.message, self.statut = message, statut


def configuree():
    return bool(getattr(settings, "ANTHROPIC_API_KEY", ""))


def modele():
    return getattr(settings, "IA_MODELE", "claude-opus-5-5")


_client = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, max_retries=2, timeout=120.0)
    return _client


def quota_restant(user, fonction):
    limite = getattr(settings, "IA_QUOTAS", {}).get(fonction)
    if not limite or user is None:
        return None
    debut = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    utilises = Utilisation.objects.filter(user=user, fonction=fonction, created_at__gte=debut).exclude(
        statut=Utilisation.Statut.ERREUR).count()
    return max(limite - utilises, 0)


def journaliser(fonction, user, reponse=None, statut=Utilisation.Statut.OK):
    u = getattr(reponse, "usage", None)
    Utilisation.objects.create(
        user=user, fonction=fonction, modele=getattr(reponse, "model", "") or modele(), statut=statut,
        tokens_entree=getattr(u, "input_tokens", 0) or 0, tokens_sortie=getattr(u, "output_tokens", 0) or 0,
        tokens_cache_lus=getattr(u, "cache_read_input_tokens", 0) or 0,
        tokens_cache_ecrits=getattr(u, "cache_creation_input_tokens", 0) or 0)


def appeler(fonction, user, *, system, messages, tools=None, format_json=None, effort="medium", max_tokens=8000,
            flux=False):
    """Un appel à l'API Messages. `flux` : diffusion (longues entrées / sorties), réponse finale renvoyée."""
    if not configuree():
        raise IAIndisponible("Le service d'intelligence artificielle n'est pas configuré.")
    output_config = {"effort": effort}
    if format_json:
        output_config["format"] = {"type": "json_schema", "schema": format_json}
    params = dict(model=modele(), max_tokens=max_tokens, system=system, messages=messages, output_config=output_config,
                  cache_control={"type": "ephemeral"}, betas=[BETA_REPLI], fallbacks="default")
    if tools:
        params["tools"] = tools
    try:
        if flux:
            with client().beta.messages.stream(**params) as stream:
                reponse = stream.get_final_message()
        else:
            reponse = client().beta.messages.create(**params)
    except anthropic.RateLimitError:
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR)
        raise IAIndisponible("Le service est très sollicité. Réessayez dans quelques instants.", 429)
    except (anthropic.APIConnectionError, anthropic.APITimeoutError):
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR)
        raise IAIndisponible("Le service d'intelligence artificielle ne répond pas. Réessayez plus tard.")
    except anthropic.APIStatusError as e:
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR)
        logger.error("Appel IA (%s) refusé par l'API : statut %s, requête %s", fonction, e.status_code,
                     getattr(e, "request_id", None))
        raise IAIndisponible("Le service d'intelligence artificielle a rencontré une erreur.")
    statut = Utilisation.Statut.REFUS if reponse.stop_reason == "refusal" else Utilisation.Statut.OK
    journaliser(fonction, user, reponse, statut)
    return reponse


def texte(reponse):
    return "\n".join(b.text for b in reponse.content if getattr(b, "type", "") == "text").strip()
