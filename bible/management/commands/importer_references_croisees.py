"""Importe les références croisées d'OpenBible.info (CC BY 4.0 — mention « OpenBible.info » affichée) :

    python manage.py importer_references_croisees chemin/cross_references.txt [--votes-min 1]

Fichier local, aucune requête réseau. Idempotent : la table est remplacée par le contenu du fichier. Les références
jugées non pertinentes par les votants (votes négatifs) sont écartées."""
import re
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from bible.livres import ALIAS_CODES
from bible.models import ReferenceCroisee

REF = re.compile(r"^(\w+)\.(\d+)\.(\d+)$")


def _point(texte):
    m = REF.match(texte.strip())
    if not m or m.group(1) not in ALIAS_CODES:
        return None
    return ALIAS_CODES[m.group(1)], int(m.group(2)), int(m.group(3))


class Command(BaseCommand):
    help = "Importe les références croisées OpenBible.info (CC BY)."

    def add_arguments(self, parser):
        parser.add_argument("fichier")
        parser.add_argument("--votes-min", type=int, default=1)

    def handle(self, fichier, votes_min, **options):
        chemin = Path(fichier)
        if not chemin.exists():
            raise CommandError(f"Fichier introuvable : {chemin}")
        lignes, ignorees = [], 0
        for i, ligne in enumerate(chemin.read_text(encoding="utf-8").splitlines()):
            if i == 0 or not ligne.strip() or ligne.startswith("#"):
                continue
            morceaux = ligne.split("\t")
            if len(morceaux) < 3:
                ignorees += 1
                continue
            de, vers, votes = morceaux[0], morceaux[1], morceaux[2]
            source, (debut, _, fin) = _point(de), vers.partition("-")
            cible, cible_fin = _point(debut), _point(fin) if fin else None
            try:
                n = int(votes)
            except ValueError:
                n = 0
            if not source or not cible or n < votes_min or (cible_fin and cible_fin[0] != cible[0]):
                ignorees += 1
                continue
            lignes.append(ReferenceCroisee(
                livre=source[0], chapitre=source[1], verset=source[2], vers_livre=cible[0], vers_chapitre=cible[1],
                vers_verset=cible[2], vers_chapitre_fin=cible_fin[1] if cible_fin else None,
                vers_verset_fin=cible_fin[2] if cible_fin else None, votes=n))
        with transaction.atomic():
            ReferenceCroisee.objects.all().delete()
            ReferenceCroisee.objects.bulk_create(lignes, batch_size=5000)
        self.stdout.write(self.style.SUCCESS(f"{len(lignes)} références croisées importées ({ignorees} écartées)."))
