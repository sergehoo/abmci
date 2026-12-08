"""Bannière d'événement dans la console : envoi réencodé (proportions conservées, sans EXIF), propagation aux dates
d'une série, droits par assemblée, retrait, fichier partagé jamais supprimé, ancien redimensionnement sans copie."""
import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from abmci.factories import make_eglise, make_user
from event.models import Evenement
from rbac.models import AccessRole, RoleAssignment

MEDIA = tempfile.mkdtemp(prefix="abmci-test-banniere-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def image(largeur=3000, hauteur=1500, format_="JPEG", nom="affiche.jpg"):
    sortie = io.BytesIO()
    Image.new("RGB", (largeur, hauteur), (120, 40, 200)).save(sortie, format=format_)
    return SimpleUploadedFile(nom, sortie.getvalue(), content_type=f"image/{format_.lower()}")


def role(user, eglise=None, *perms):
    r = AccessRole.objects.create(code=f"ev-{user.username}", name="Test", portee="assemblee" if eglise else "national",
                                  permissions=list(perms or ["evenements.view", "evenements.update"]))
    RoleAssignment.objects.create(user=user, role=r, eglise=eglise)
    return user


@override_settings(MEDIA_ROOT=MEDIA)
class BanniereTests(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("A"), make_eglise("B")
        debut = timezone.now() + timedelta(days=3)
        self.ev = Evenement.objects.create(titre="Culte", lieu="Temple", description="d", eglise=self.a,
                                           date_debut=debut, date_fin=debut + timedelta(hours=2))
        self.client = APIClient()
        self.client.force_login(role(make_user("resp", staff=True), self.a))

    def url(self, ev=None):
        return f"/api/v2/console/evenements/{(ev or self.ev).pk}/banniere/"

    def test_envoi_reencode_sans_deformer(self):
        r = self.client.post(self.url(), {"banner": image(3000, 1500)}, format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["banner"].endswith(".jpg"))
        self.ev.refresh_from_db()
        with default_storage.open(self.ev.banner.name, "rb") as f:
            img = Image.open(f)
            self.assertEqual((img.format, img.size), ("JPEG", (1920, 960)))  # 2:1 conservé, 1920 px au plus
        # Un enregistrement ultérieur de l'événement ne recopie plus la bannière (ancien redimensionnement)
        avant = set(default_storage.listdir("event/banner")[1])
        self.client.patch(f"/api/v2/console/evenements/{self.ev.pk}/", {"lieu": "Grand temple"}, format="json")
        self.assertEqual(set(default_storage.listdir("event/banner")[1]), avant)

    def test_png_transparent_et_fichier_invalide(self):
        sortie = io.BytesIO()
        Image.new("RGBA", (800, 400), (0, 0, 0, 0)).save(sortie, format="PNG")
        r = self.client.post(self.url(), {"banner": SimpleUploadedFile("t.png", sortie.getvalue())}, format="multipart")
        self.assertEqual(r.status_code, 200)
        faux = SimpleUploadedFile("x.jpg", b"pas une image")
        self.assertEqual(self.client.post(self.url(), {"banner": faux}, format="multipart").status_code, 400)
        self.assertEqual(self.client.post(self.url(), {}, format="multipart").status_code, 400)

    def test_droits_par_assemblee(self):
        debut = timezone.now() + timedelta(days=3)
        autre = Evenement.objects.create(titre="X", lieu="L", description="d", eglise=self.b, date_debut=debut,
                                         date_fin=debut + timedelta(hours=1))
        self.assertEqual(self.client.post(self.url(autre), {"banner": image()}, format="multipart").status_code, 404)
        lecteur = APIClient()
        lecteur.force_login(role(make_user("lecteur", staff=True), self.a, "evenements.view"))
        self.assertEqual(lecteur.post(self.url(), {"banner": image()}, format="multipart").status_code, 403)

    def test_serie_suit_puis_retrait_sans_supprimer_un_fichier_partage(self):
        self.ev.is_recurrent = True
        self.ev.save()
        debut = self.ev.date_debut + timedelta(days=7)
        enfant = Evenement.objects.create(titre="Culte", lieu="Temple", description="d", eglise=self.a, parent=self.ev,
                                          date_debut=debut, date_fin=debut + timedelta(hours=2))
        propre = Evenement.objects.create(titre="Culte spécial", lieu="Temple", description="d", eglise=self.a,
                                          parent=self.ev, date_debut=debut + timedelta(days=7),
                                          date_fin=debut + timedelta(days=7, hours=2))
        propre.banner.save("propre.jpg", ContentFile(image(400, 200).read()), save=False)
        Evenement.objects.filter(pk=propre.pk).update(banner=propre.banner.name)
        self.client.post(self.url(), {"banner": image()}, format="multipart")
        self.ev.refresh_from_db(), enfant.refresh_from_db(), propre.refresh_from_db()
        self.assertEqual(enfant.banner.name, self.ev.banner.name)  # la date sans bannière suit la série
        self.assertNotEqual(propre.banner.name, self.ev.banner.name)  # une bannière propre est conservée
        nom = self.ev.banner.name
        # Retrait sur une date seulement : le fichier, encore utilisé par la série, reste
        self.client.delete(self.url(enfant))
        self.assertTrue(default_storage.exists(nom))
        # Retrait sur l'événement d'origine : plus personne ne l'utilise → fichier supprimé
        r = self.client.delete(self.url())
        self.assertIsNone(r.json()["banner"])
        self.assertFalse(default_storage.exists(nom))
