"""Prépare une charge locale des salons (base de recette uniquement) : N salons intégrés « tous », M comptes de
charge inscrits par salon, jetons JWT écrits dans un fichier hors dépôt.

    CHARGE_SALONS=10 CHARGE_PAR_SALON=50 CHARGE_SORTIE=/chemin/jetons.json \
        python manage.py shell -c "exec(open('scripts/charge/preparer_salons.py').read())"

Nettoyage : CHARGE_NETTOYER=1 (supprime comptes « charge.salon.* » et salons « [CHARGE] »)."""
import json
import os
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from spiritualite.models import InscriptionSalon, SalonPriere

assert settings.DEBUG or os.getenv("DJANGO_ENV") != "prod", "Jamais en production"
User = get_user_model()
if os.getenv("CHARGE_NETTOYER"):
    print("salons", SalonPriere.objects.filter(titre__startswith="[CHARGE]").delete()[0],
          "comptes", User.objects.filter(username__startswith="charge.salon.").delete()[0])
else:
    n_salons, par_salon = int(os.getenv("CHARGE_SALONS", "10")), int(os.getenv("CHARGE_PAR_SALON", "50"))
    sortie = {"salons": []}
    for i in range(n_salons):
        comptes = []
        for j in range(par_salon):
            u, _ = User.objects.get_or_create(username=f"charge.salon.{i:03d}.{j:03d}",
                                              defaults={"email": f"charge.salon.{i:03d}.{j:03d}@recette.invalid"})
            comptes.append(u)
        s = SalonPriere.objects.create(titre=f"[CHARGE] Salon {i}", debut=timezone.now(), duree_minutes=120,
                                       visibilite="tous", mode="integre", organisateur=comptes[0], capacite=500)
        InscriptionSalon.objects.bulk_create([InscriptionSalon(salon=s, user=u) for u in comptes], ignore_conflicts=True)
        sortie["salons"].append({"id": s.pk, "jetons": [str(AccessToken.for_user(u)) for u in comptes]})
    json.dump(sortie, open(os.environ["CHARGE_SORTIE"], "w"))
    print(f"{n_salons} salons × {par_salon} comptes prêts")
