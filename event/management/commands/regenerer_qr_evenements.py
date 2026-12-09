"""Régénère le QR code PNG des événements à venir au format adresse (/q/<code>), lisible par l'appareil photo.

    python manage.py regenerer_qr_evenements [--simulation]

Les QR déjà imprimés (code seul) restent valables : l'application les lit toujours ; seule la lecture par
l'appareil photo (pointage web sans application) exige le nouveau format."""
from django.core.management.base import BaseCommand
from django.utils import timezone

from event.models import Evenement


class Command(BaseCommand):
    help = "Régénère le QR PNG des événements à venir (format adresse /q/<code>)."

    def add_arguments(self, parser):
        parser.add_argument("--simulation", action="store_true")

    def handle(self, *args, simulation=False, **options):
        qs = Evenement.objects.filter(date_fin__gte=timezone.now()).order_by("date_debut")
        n = 0
        for ev in qs.iterator():
            n += 1
            if not simulation:
                ev.generate_and_save_qr_code()
                Evenement.objects.filter(pk=ev.pk).update(qr_code=ev.qr_code.name)
        self.stdout.write(f"{n} événement(s) à venir {'à régénérer' if simulation else 'régénéré(s)'}.")
