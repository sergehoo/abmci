"""Initialise le thème annuel officiel (par défaut 2026 : « Année du témoignage », Ésaïe 60:20-22).

L'exhortation et le credo ne sont jamais générés : ils restent vides tant que l'équipe ne les a pas saisis dans la
console. Le thème est créé en validation pastorale ; comme sa période est déjà commencée, il n'est ni publié dans le
fil ni notifié à son lancement (désactivable avec --lancement). Idempotent : un thème existant n'est pas modifié,
sauf le visuel si --visuel est fourni."""
from datetime import date

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError

from vision.models import ThemeSpirituel
from vision.references import valider
from vision.services import preparer_visuel, vider_cache

OFFICIELS = {2026: ("Année du témoignage", ["Ésaïe 60:20-22"], ["temoignage", "lumiere", "esperance"])}


class Command(BaseCommand):
    help = "Crée le thème annuel officiel (sans exhortation ni credo inventés)."

    def add_arguments(self, parser):
        parser.add_argument("--annee", type=int, default=2026)
        parser.add_argument("--visuel", help="Chemin du visuel officiel (JPEG, PNG ou WebP)")
        parser.add_argument("--lancement", action="store_true",
                            help="Publier dans le fil et notifier au lancement (désactivé par défaut)")

    def handle(self, *args, annee, visuel=None, lancement=False, **options):
        if annee not in OFFICIELS:
            raise CommandError(f"Aucun thème officiel connu pour {annee} : saisissez-le dans la console.")
        titre, references, themes = OFFICIELS[annee]
        theme = ThemeSpirituel.objects.filter(niveau="annuel", annee=annee).exclude(statut="retire").first()
        if theme is None:
            theme = ThemeSpirituel.objects.create(
                niveau="annuel", annee=annee, titre=titre, debut=date(annee, 1, 1), fin=date(annee, 12, 31),
                references=valider("LSG", references), themes=themes, fond="aube",
                statut=ThemeSpirituel.Statut.EN_VALIDATION, publier_fil=lancement, notifier=lancement)
            self.stdout.write(f"Thème {annee} créé (en validation pastorale) : {theme.titre}.")
        else:
            self.stdout.write(f"Thème {annee} déjà présent ({theme.get_statut_display()}) : inchangé.")
        if visuel:
            with open(visuel, "rb") as f:
                hd, web = preparer_visuel(File(f, name=visuel))
            theme.visuel.save(hd.name, hd, save=False)
            theme.visuel_web.save(web.name, web, save=False)
            theme.save(update_fields=["visuel", "visuel_web"])
            self.stdout.write("Visuel officiel enregistré (original HD et variante optimisée).")
        else:
            self.stdout.write("Visuel officiel non fourni : à ajouter dans la console (Vision spirituelle).")
        vider_cache()
