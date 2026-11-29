"""Importe une édition biblique depuis un fichier local (aucune requête réseau) :

    python manage.py importer_bible KJV usfm chemin/eng-kjv2006_usfm.zip [--integrite] [--sqlite]

Idempotent : rejouer le même fichier ne modifie rien. Refusé pour une édition sous droits sans licence accordée.
La publication reste une décision de la console (Bible → Éditions), après contrôle d'intégrité."""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from bible.importeurs import ErreurImport, generer_sqlite, importer, lire, verifier_integrite
from fidele.models import BibleVersion


class Command(BaseCommand):
    help = "Importe une édition biblique (USFM, USX, JSON, SQLite, VPL)."

    def add_arguments(self, parser):
        parser.add_argument("version")
        parser.add_argument("format", choices=["usfm", "usx", "json", "sqlite", "vpl"])
        parser.add_argument("fichier")
        parser.add_argument("--integrite", action="store_true", help="Contrôle d'intégrité après l'import")
        parser.add_argument("--sqlite", action="store_true", help="Génère l'export hors ligne")

    def handle(self, version, format, fichier, integrite, sqlite, **options):
        v = BibleVersion.objects.filter(code=version).first()
        if v is None:
            raise CommandError(f"Édition inconnue : {version} (créez sa fiche dans la console).")
        chemin = Path(fichier)
        if not chemin.exists():
            raise CommandError(f"Fichier introuvable : {chemin}")
        try:
            bilan = importer(v, lire(format, chemin.name, chemin.read_bytes()))
        except ErreurImport as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(f"{v.code} : " + ", ".join(f"{k} {n}" for k, n in bilan.items())))
        if integrite:
            r = verifier_integrite(v)
            etat = "OK" if v.integrite_ok else "À CORRIGER : " + " ; ".join(r["erreurs"])
            approches = r.get("livres_approches") or []
            self.stdout.write(f"Intégrité {etat} — {r['versets']} versets, {r['versets_manquants']} manquant(s), "
                              f"{len(r.get('discontinuites') or [])} discontinuité(s), {r.get('vides', 0)} vide(s)"
                              + (f", correspondance approchée : {', '.join(approches)}" if approches else ""))
            for exemple in (r.get("exemples_manquants") or [])[:10]:
                self.stdout.write(f"  manquant : {exemple}")
        if sqlite:
            self.stdout.write(f"Export hors ligne : {generer_sqlite(v)}")
