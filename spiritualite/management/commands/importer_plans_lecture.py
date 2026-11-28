"""Import idempotent du catalogue officiel des plans de lecture (spiritualite.catalogue).

    python manage.py importer_plans_lecture [--plans bible-365,priere] [--simulation]

Crée ou met à jour chaque plan par son code de modèle ; rien n'est publié (publication et validation
pastorale dans la console). Le programme d'un plan qui a déjà des inscrits n'est jamais réécrit s'il diffère :
le plan est signalé et laissé tel quel (les progressions sont conservées)."""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from spiritualite.catalogue import PLANS, construire
from spiritualite.models import JourPlan, PlanLecture


class Command(BaseCommand):
    help = "Importe le catalogue officiel des plans de lecture biblique (idempotent, non publié)."

    def add_arguments(self, parser):
        parser.add_argument("--plans", default="", help="Codes séparés par des virgules (défaut : tous)")
        parser.add_argument("--simulation", action="store_true")

    def handle(self, *args, plans="", simulation=False, **options):
        codes = [c.strip() for c in plans.split(",") if c.strip()] or list(PLANS)
        inconnus = [c for c in codes if c not in PLANS]
        if inconnus:
            raise CommandError(f"Plans inconnus : {', '.join(inconnus)}")
        bilan = {"crees": 0, "mis_a_jour": 0, "inchanges": 0, "proteges": 0}
        for code in codes:
            meta, jours = construire(code)
            with transaction.atomic():
                plan = PlanLecture.objects.filter(modele=code).first()
                attendu = [(i, titre, lectures) for i, (titre, lectures) in enumerate(jours, 1)]
                if plan is None:
                    bilan["crees"] += 1
                    if not simulation:
                        plan = PlanLecture.objects.create(modele=code, version="LSG", publie=False, **meta)
                        JourPlan.objects.bulk_create([JourPlan(plan=plan, numero=i, titre=t, lectures=l)
                                                      for i, t, l in attendu])
                    self.stdout.write(f"+ {code} ({len(jours)} jours)")
                    continue
                actuel = [(j.numero, j.titre, j.lectures) for j in plan.jours.order_by("numero")]
                meta_change = any(getattr(plan, k) != v for k, v in meta.items())
                if actuel == attendu and not meta_change:
                    bilan["inchanges"] += 1
                    continue
                if actuel != attendu and plan.inscriptions.exists():
                    bilan["proteges"] += 1
                    self.stdout.write(self.style.WARNING(f"! {code} : programme différent mais plan suivi, laissé tel quel"))
                    continue
                bilan["mis_a_jour"] += 1
                if simulation:
                    continue
                for k, v in meta.items():
                    setattr(plan, k, v)
                plan.save()
                if actuel != attendu:
                    # les textes pastoraux déjà rédigés sont conservés par numéro de jour
                    textes = {j.numero: j for j in plan.jours.all()}
                    plan.jours.all().delete()
                    JourPlan.objects.bulk_create([JourPlan(
                        plan=plan, numero=i, titre=t, lectures=l,
                        **({k: getattr(textes[i], k) for k in ("meditation", "priere", "question", "application")}
                           if i in textes else {})) for i, t, l in attendu])
                self.stdout.write(f"~ {code}")
        self.stdout.write(self.style.SUCCESS(
            ("Simulation : " if simulation else "") + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in bilan.items())))
