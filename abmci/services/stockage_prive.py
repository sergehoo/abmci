"""Stockage privé (CV…) : hors de MEDIA_ROOT, donc jamais servi par /media/ ; lecture uniquement par des vues
qui vérifient les droits. Le champ référence la fonction `stockage` (callable) : les migrations ne figent aucun
chemin et l'emplacement suit `settings.PRIVATE_MEDIA_ROOT` (monté sur un volume persistant en production)."""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class StockagePrive(FileSystemStorage):
    def __init__(self):
        super().__init__(base_url=None)

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    def url(self, name):
        raise ValueError("Fichier privé : aucune URL publique.")


stockage_prive = StockagePrive()


def stockage():
    return stockage_prive
