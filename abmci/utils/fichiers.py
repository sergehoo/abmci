"""Chemins d'upload des fichiers privés (messagerie, prières, dossiers pastoraux).

/media/ est servi sans contrôle d'accès : l'URL d'un fichier privé ne doit pas être devinable. Le nom d'origine
(« vocal_<horodatage>.m4a », « IMG_2026… .jpg », « contrat.pdf ») est remplacé par un identifiant aléatoire de
128 bits ; seule l'extension est conservée. Les fichiers déjà enregistrés gardent leur chemin."""
import os
import re
import uuid

from django.utils import timezone
from django.utils.deconstruct import deconstructible


@deconstructible
class NomAleatoire:
    def __init__(self, dossier):
        self.dossier = dossier

    def __call__(self, instance, filename):
        extension = os.path.splitext(filename or "")[1].lower()
        extension = extension if re.fullmatch(r"\.[a-z0-9]{1,8}", extension) else ""
        return os.path.join(timezone.now().strftime(self.dossier), f"{uuid.uuid4().hex}{extension}")

    def __eq__(self, autre):
        return isinstance(autre, NomAleatoire) and self.dossier == autre.dossier

    def __hash__(self):
        return hash(self.dossier)
