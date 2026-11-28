"""Tâches Celery Bible 2.0 : import d'un fichier téléversé depuis la console (long : jusqu'à ~32 000 versets)."""
import logging

from celery import shared_task
from django.utils import timezone

from .importeurs import ErreurImport, generer_sqlite, importer, lire, verifier_integrite
from .models import ImportBible

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=0)
def importer_fichier(self, import_id):
    imp = ImportBible.objects.select_related("version").filter(pk=import_id).first()
    if imp is None or imp.statut not in (ImportBible.Statut.EN_ATTENTE, ImportBible.Statut.ECHEC):
        return  # déjà traité (idempotence d'une tâche rejouée)
    imp.statut = ImportBible.Statut.EN_COURS
    imp.save(update_fields=["statut"])
    try:
        with imp.fichier.open("rb") as f:
            octets = f.read()
        bilan = importer(imp.version, lire(imp.format, imp.nom_fichier, octets))
        integrite = verifier_integrite(imp.version)
        if imp.version.publiee and imp.version.telechargeable:
            generer_sqlite(imp.version)
        imp.rapport = {**bilan, "integrite_ok": imp.version.integrite_ok, "erreurs": integrite["erreurs"],
                       "versets_manquants": integrite["versets_manquants"]}
        imp.statut = ImportBible.Statut.TERMINE
    except ErreurImport as e:
        imp.rapport, imp.statut = {"erreur": str(e)}, ImportBible.Statut.ECHEC
    except Exception:  # fichier corrompu, format inattendu : l'édition reste intacte (transaction)
        logger.exception("Import biblique %s en échec", import_id)
        imp.rapport, imp.statut = {"erreur": "Fichier illisible ou format inattendu."}, ImportBible.Statut.ECHEC
    imp.termine_le = timezone.now()
    imp.save(update_fields=["rapport", "statut", "termine_le"])
