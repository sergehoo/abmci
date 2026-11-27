"""Accès à Claude (SDK Anthropic officiel) : fournisseur, modèle par fonction, activation, quotas, plafond budgétaire,
appel et journal de consommation.

- Fournisseur configurable (IA_FOURNISSEUR) : API Claude, Claude Platform on AWS, Amazon Bedrock, Google Cloud,
  Vertex AI ou Microsoft Foundry. Identifiants lus dans l'environnement, jamais journalisés ni renvoyés.
- Modèle, effort, quota et activation réglables par fonction dans la console (ConfigurationIA) ; valeurs par défaut
  issues de l'environnement : aucun modèle n'est fixé dans le code.
- Plafond de dépense mensuel global : au-delà, aucun appel n'est envoyé.
- Aucun repli vers un autre modèle : un refus du modèle est journalisé et traité par l'appelant (garde-fous intacts).
- Chaque appel journalise les jetons consommés (aucun contenu)."""
import logging

import anthropic
from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from .models import ConfigurationIA, Utilisation

logger = logging.getLogger(__name__)

FOURNISSEURS = {
    "anthropic": "API Claude (Anthropic)",
    "aws": "Claude Platform on AWS",
    "bedrock": "Amazon Bedrock",
    "google_cloud": "Claude sur Google Cloud",
    "vertex": "Google Vertex AI",
    "foundry": "Microsoft Foundry",
}
FONCTIONS = {
    "assistant": "Assistant spirituel",
    "copilote": "Copilote administratif",
    "predication": "Analyse des prédications",
    "traduction": "Traduction",
    "transcription": "Transcription audio",
}
EFFORTS = ["low", "medium", "high", "xhigh", "max"]


class IAIndisponible(Exception):
    def __init__(self, message, statut=503):
        super().__init__(message)
        self.message, self.statut = message, statut


# --- Configuration -----------------------------------------------------------------------------------------------

def fournisseur():
    return getattr(settings, "IA_FOURNISSEUR", "anthropic") or "anthropic"


def configuree():
    """Identifiants présents : clé API pour l'API Claude ; pour un fournisseur cloud, choix explicite (le SDK lit
    ses identifiants dans l'environnement et une erreur d'authentification rend le service indisponible)."""
    f = fournisseur()
    if f == "anthropic":
        return bool(getattr(settings, "ANTHROPIC_API_KEY", ""))
    return f in FOURNISSEURS


def configuration():
    return ConfigurationIA.objects.filter(pk=1).first() or ConfigurationIA(pk=1)


def reglage(code, conf=None):
    return ((conf or configuration()).fonctions or {}).get(code) or {}


def fonction_active(code, conf=None):
    return reglage(code, conf).get("active", True) is not False


def modele(code=None, conf=None):
    return (reglage(code, conf).get("modele") if code else "") or getattr(settings, "IA_MODELE", "")


def effort(code, defaut, conf=None):
    e = reglage(code, conf).get("effort")
    return e if e in EFFORTS else defaut


def quota(code, conf=None):
    q = reglage(code, conf).get("quota")
    return int(q) if isinstance(q, int) and q >= 0 else getattr(settings, "IA_QUOTAS", {}).get(code)


def urgences(conf=None):
    return ((conf or configuration()).numeros_urgence or "").strip() or settings.IA_URGENCES


def budget_mensuel(conf=None):
    b = (conf or configuration()).budget_mensuel_usd
    return float(b) if b is not None else float(getattr(settings, "IA_BUDGET_MENSUEL_USD", 0))


# --- Coûts et plafond ----------------------------------------------------------------------------------------------

def tarif(nom_modele):
    tarifs = getattr(settings, "IA_TARIFS", {})
    nom = (nom_modele or "").removeprefix("anthropic.")
    if nom in tarifs:
        return tarifs[nom]
    # Modèle sans tarif connu : compté au plus cher pour que le plafond reste prudent.
    return max(tarifs.values(), key=lambda t: t.get("sortie", 0), default={})


def cout(lignes):
    """lignes : [{modele, entree, sortie, cache_lu, cache_ecrit}] → coût estimé (USD)."""
    total = 0.0
    for l in lignes:
        t = tarif(l.get("modele"))
        total += ((l.get("entree") or 0) * t.get("entree", 0) + (l.get("sortie") or 0) * t.get("sortie", 0)
                  + (l.get("cache_lu") or 0) * t.get("cache_lu", 0)
                  + (l.get("cache_ecrit") or 0) * t.get("cache_ecrit", 0)) / 1e6
    return total


SOMMES = dict(entree=Sum("tokens_entree"), sortie=Sum("tokens_sortie"), cache_lu=Sum("tokens_cache_lus"),
              cache_ecrit=Sum("tokens_cache_ecrits"))


def depense_du_mois():
    debut = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return cout(Utilisation.objects.filter(created_at__gte=debut).values("modele").annotate(**SOMMES))


def budget_atteint(conf=None):
    return depense_du_mois() >= budget_mensuel(conf)


def quota_restant(user, fonction, conf=None):
    limite = quota(fonction, conf)
    if limite is None or user is None:
        return None  # pas de quota individuel pour cette fonction
    if limite == 0:
        return 0
    debut = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    utilises = Utilisation.objects.filter(user=user, fonction=fonction, created_at__gte=debut).exclude(
        statut=Utilisation.Statut.ERREUR).count()
    return max(limite - utilises, 0)


def etat(code, user=None):
    """Disponibilité d'une fonction pour l'affichage (sans appel au modèle)."""
    conf = configuration()
    return {"configure": configuree(), "active": fonction_active(code, conf), "budget_atteint": budget_atteint(conf),
            "quota_restant": quota_restant(user, code, conf) if user else None}


# --- Client et appel -----------------------------------------------------------------------------------------------

_clients = {}


def client():
    f = fournisseur()
    if f not in _clients:
        options = dict(max_retries=2, timeout=120.0)
        if f == "anthropic":
            _clients[f] = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, **options)
        elif f == "aws":
            _clients[f] = anthropic.AnthropicAWS(**options)
        elif f == "bedrock":
            _clients[f] = anthropic.AnthropicBedrockMantle(**options)
        elif f == "google_cloud":
            _clients[f] = anthropic.AnthropicGoogleCloud(**options)
        elif f == "vertex":
            _clients[f] = anthropic.AnthropicVertex(**options)
        elif f == "foundry":
            _clients[f] = anthropic.AnthropicFoundry(**options)
        else:
            raise IAIndisponible("Fournisseur d'intelligence artificielle inconnu.")
    return _clients[f]


def journaliser(fonction, user, reponse=None, statut=Utilisation.Statut.OK, nom_modele=""):
    u = getattr(reponse, "usage", None)
    Utilisation.objects.create(
        user=user, fonction=fonction, modele=(getattr(reponse, "model", "") or nom_modele or modele(fonction))[:60],
        statut=statut, tokens_entree=getattr(u, "input_tokens", 0) or 0,
        tokens_sortie=getattr(u, "output_tokens", 0) or 0,
        tokens_cache_lus=getattr(u, "cache_read_input_tokens", 0) or 0,
        tokens_cache_ecrits=getattr(u, "cache_creation_input_tokens", 0) or 0)


def verifier_disponibilite(fonction, conf=None):
    conf = conf or configuration()
    if not configuree():
        raise IAIndisponible("Le service d'intelligence artificielle n'est pas configuré.")
    if not fonction_active(fonction, conf):
        raise IAIndisponible("Cette fonction d'intelligence artificielle est désactivée par l'administration.")
    if not modele(fonction, conf):
        raise IAIndisponible("Aucun modèle d'intelligence artificielle n'est configuré.")
    if budget_atteint(conf):
        raise IAIndisponible("Le budget mensuel de l'intelligence artificielle est atteint. Réessayez le mois prochain.")
    return conf


def appeler(fonction, user, *, system, messages, tools=None, format_json=None, effort_defaut="medium",
            max_tokens=8000, flux=False):
    """Un appel à l'API Messages. `flux` : diffusion (longues entrées / sorties), réponse finale renvoyée."""
    conf = verifier_disponibilite(fonction)
    nom_modele = modele(fonction, conf)
    output_config = {"effort": effort(fonction, effort_defaut, conf)}
    if format_json:
        output_config["format"] = {"type": "json_schema", "schema": format_json}
    params = dict(model=nom_modele, max_tokens=max_tokens, system=system, messages=messages,
                  output_config=output_config, cache_control={"type": "ephemeral"})
    if tools:
        params["tools"] = tools
    try:
        if flux:
            with client().messages.stream(**params) as stream:
                reponse = stream.get_final_message()
        else:
            reponse = client().messages.create(**params)
    except anthropic.RateLimitError:
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR, nom_modele=nom_modele)
        raise IAIndisponible("Le service est très sollicité. Réessayez dans quelques instants.", 429)
    except (anthropic.APIConnectionError, anthropic.APITimeoutError):
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR, nom_modele=nom_modele)
        raise IAIndisponible("Le service d'intelligence artificielle ne répond pas. Réessayez plus tard.")
    except anthropic.APIStatusError as e:
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR, nom_modele=nom_modele)
        logger.error("Appel IA (%s, %s) refusé par l'API : statut %s, requête %s", fonction, fournisseur(),
                     e.status_code, getattr(e, "request_id", None))
        raise IAIndisponible("Le service d'intelligence artificielle a rencontré une erreur.")
    except anthropic.AnthropicError as e:  # identifiants cloud absents ou invalides (levée côté client)
        journaliser(fonction, user, statut=Utilisation.Statut.ERREUR, nom_modele=nom_modele)
        logger.error("Appel IA (%s, %s) impossible : %s", fonction, fournisseur(), type(e).__name__)
        raise IAIndisponible("Le service d'intelligence artificielle n'est pas correctement configuré.")
    statut = Utilisation.Statut.REFUS if reponse.stop_reason == "refusal" else Utilisation.Statut.OK
    journaliser(fonction, user, reponse, statut)
    return reponse


def texte(reponse):
    return "\n".join(b.text for b in reponse.content if getattr(b, "type", "") == "text").strip()


def budget_info():
    conf = configuration()
    depense = depense_du_mois()
    plafond = budget_mensuel(conf)
    return {"plafond_usd": round(plafond, 2), "depense_mois_usd": round(depense, 2),
            "atteint": depense >= plafond, "taux": round(depense / plafond * 100, 1) if plafond else 100.0}
