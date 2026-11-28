"""Suppression définitive d'un compte à la demande de l'utilisateur (exigence Google Play / App Store).

- Les données rattachées au compte sont supprimées en cascade (fiche fidèle, prières, messages, candidatures…).
- Les fichiers de ces données (photo, audios de prière, pièces jointes, CV…) sont effacés du stockage après la
  validation de la transaction : `delete()` ne touche jamais aux fichiers.
- L'historique (django-simple-history) des lignes supprimées est purgé, y compris l'instantané « suppression »
  que simple-history crée à la suppression : il recopiait toute la fiche (nom, téléphone, date de naissance…).
- Les pièces comptables (dons, commandes de billets) sont conservées sans lien vers le compte (SET_NULL).
"""
import logging

from django.db import models, router, transaction
from django.db.models.deletion import Collector

logger = logging.getLogger(__name__)


def _a_des_fichiers(modele):
    return any(isinstance(f, models.FileField) for f in modele._meta.concrete_fields)


def _historique(modele):
    try:
        return modele.history.model
    except AttributeError:
        return None


def supprimer_compte(user):
    using = router.db_for_write(user.__class__, instance=user)
    collecteur = Collector(using=using)
    collecteur.collect([user])

    a_supprimer = {}  # modèle -> instances supprimées en cascade (y compris les suppressions rapides)
    for modele, instances in collecteur.data.items():
        a_supprimer.setdefault(modele, []).extend(instances)
    for qs in collecteur.fast_deletes:
        if _a_des_fichiers(qs.model) or _historique(qs.model):
            a_supprimer.setdefault(qs.model, []).extend(qs)

    fichiers = []
    for modele, instances in a_supprimer.items():
        champs = [f for f in modele._meta.concrete_fields if isinstance(f, models.FileField)]
        for obj in instances:
            for champ in champs:
                fichier = getattr(obj, champ.attname)
                if fichier and fichier.name and fichier.name != champ.default:
                    fichiers.append((fichier.storage, fichier.name))

    with transaction.atomic(using=using):
        user.delete()
        for modele, instances in a_supprimer.items():
            historique = _historique(modele)
            if historique is not None:
                pk = modele._meta.pk.attname
                historique.objects.using(using).filter(**{f"{pk}__in": [getattr(o, pk) for o in instances]}).delete()

    def effacer_fichiers():
        for stockage, nom in fichiers:
            try:
                stockage.delete(nom)
            except Exception:  # un fichier manquant ne doit pas faire échouer la suppression
                logger.warning("Fichier non effacé lors d'une suppression de compte (%s)", type(stockage).__name__)

    transaction.on_commit(effacer_fichiers, using=using)
    return len(fichiers)
