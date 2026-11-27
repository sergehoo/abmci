"""Lot 07, vague 2 — Alliance Business (INN-19) : vérification, annuaire public, recherche, mise en relation."""
import io
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from emploi.tests import PUSH, BaseModules

from .models import Entreprise


def image(nom="photo.png"):
    flux = io.BytesIO()
    Image.new("RGB", (8, 8), "navy").save(flux, format="PNG")
    return SimpleUploadedFile(nom, flux.getvalue(), content_type="image/png")


class BusinessTests(BaseModules):
    def setUp(self):
        super().setUp()
        self.artisan = self.membre()
        self.moderateur = self.membre(role=self.local_eb)  # vérification de l'assemblée de Cocody

    def fiche(self, **extra):
        data = {"nom": "Menuiserie Grâce", "type": "artisan", "activites": ["Menuiserie", "Ébénisterie"],
                "description": "Meubles sur mesure.", "telephone": "+2250700000000", "ville": "Abidjan",
                "lat": 5.35, "lng": -3.98, "soumettre": True, **extra}
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(self.artisan).post(reverse("business:mes-fiches"), data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json(), push

    def verifier(self, pk, qui=None):
        return self.session(qui or self.moderateur).post(reverse("console:fiche-business", args=[pk]),
                                                         {"action": "verifier"}, format="json")

    def test_verification_avant_publication(self):
        f, push = self.fiche()
        self.assertEqual(f["statut"], "verification")
        self.assertIn(self.moderateur.pk, push.call_args.args[0])
        self.assertEqual(APIClient().get(reverse("business:entreprise", args=[f["slug"]])).status_code, 404)
        autre = self.membre(eglise="yop", role=self.local_eb)
        self.assertEqual(self.verifier(f["id"], autre).status_code, 404)  # hors de sa portée
        r = self.verifier(f["id"])
        self.assertEqual(r.json()["statut"], "verifiee")
        public = APIClient().get(reverse("business:entreprise", args=[f["slug"]])).json()
        self.assertEqual((public["telephone"], public["activites"]), ("+2250700000000", ["Menuiserie", "Ébénisterie"]))
        self.jwt(self.artisan).patch(reverse("business:ma-fiche", args=[f["id"]]), {"afficher_contacts": False},
                                     format="json")
        self.assertIsNone(APIClient().get(reverse("business:entreprise", args=[f["slug"]])).json()["telephone"])
        # Changement d'identité : nouvelle vérification
        r = self.jwt(self.artisan).patch(reverse("business:ma-fiche", args=[f["id"]]), {"nom": "Grâce Meubles"},
                                         format="json")
        self.assertEqual(r.json()["statut"], "verification")

    def test_recherche_categories_et_proximite(self):
        f, _ = self.fiche()
        self.verifier(f["id"])
        anonyme = APIClient()
        self.assertEqual(anonyme.get(reverse("business:entreprises"), {"q": "ébénisterie"}).json()["count"], 1)
        self.assertEqual(anonyme.get(reverse("business:entreprises"), {"type": "entreprise"}).json()["count"], 0)
        self.assertEqual(anonyme.get(reverse("business:entreprises"), {"ville": "abidjan"}).json()["count"], 1)
        proche = anonyme.get(reverse("business:entreprises"), {"lat": 5.36, "lng": -3.99, "rayon": 10}).json()
        self.assertEqual(proche["count"], 1)
        self.assertLess(proche["results"][0]["distance_km"], 5)
        self.assertEqual(anonyme.get(reverse("business:entreprises"), {"lat": 7.69, "lng": -5.03, "rayon": 20})
                         .json()["count"], 0)  # Bouaké
        cats = anonyme.get(reverse("business:categories")).json()["categories"]
        self.assertEqual(cats[0]["nom"], "Activité")

    def test_photos_prestations_et_mise_en_relation(self):
        f, _ = self.fiche()
        c = self.jwt(self.artisan)
        for _ in range(6):
            self.assertEqual(c.post(reverse("business:photos", args=[f["id"]]), {"image": image()}).status_code, 201)
        self.assertEqual(c.post(reverse("business:photos", args=[f["id"]]), {"image": image()}).status_code, 400)
        c.post(reverse("business:prestations", args=[f["id"]]), {"titre": "Cuisine équipée", "prix_indicatif": "dès 450 000"},
               format="json")
        self.verifier(f["id"])
        client = self.membre(eglise=None)
        k = self.jwt(client)
        fiche = APIClient().get(reverse("business:entreprise", args=[f["slug"]])).json()
        self.assertEqual((len(fiche["photos"]), fiche["prestations"][0]["titre"]), (6, "Cuisine équipée"))
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = k.post(reverse("business:contact", args=[f["slug"]]), {"message": "Devis pour une cuisine",
                                                                       "telephone": "+2250500000000"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(push.call_args.args[0], {self.artisan.pk})
        self.assertEqual(k.post(reverse("business:contact", args=[f["slug"]]), {"message": "Relance"},
                                format="json").status_code, 429)
        self.assertEqual(c.post(reverse("business:contact", args=[f["slug"]]), {"message": "moi"},
                                format="json").status_code, 400)
        recues = c.get(reverse("business:demandes-recues", args=[f["id"]])).json()
        self.assertEqual(recues[0]["demandeur"]["telephone"], "+2250500000000")
        k.post(reverse("business:favori", args=[f["slug"]]))
        self.assertEqual(len(k.get(reverse("business:favoris")).json()), 1)
        self.assertEqual(Entreprise.objects.get().favoris.count(), 1)
