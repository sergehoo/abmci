"""P0 photo de profil : envoi multipart réel, photo nettoyée (EXIF/GPS retirés, réorientée, redimensionnée, nom
aléatoire), ancienne photo supprimée seulement après succès, faux fichiers refusés, erreurs toujours en JSON
(stockage non inscriptible : 503 ; erreur imprévue : 500 avec référence ; jamais de page HTML)."""
import io
import shutil
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_user


def _jpeg(l=3000, h=4000, gps=True):
    img = Image.new("RGB", (l, h), "orange")
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation : rotation 90°
    if gps:
        exif[0x8825] = {1: "N", 2: (5.0, 20.0, 0.0)}  # position GPS
    b = io.BytesIO()
    img.save(b, "JPEG", exif=exif.tobytes())
    return b.getvalue()


class PhotoProfilTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        self.reglages = override_settings(MEDIA_ROOT=self.media)
        self.reglages.enable()
        self.addCleanup(self.reglages.disable)
        self.u = make_user("photo.profil")
        self.f = fidele_of(self.u)
        self.c = APIClient()
        self.c.force_authenticate(self.u)

    def envoyer(self, contenu, nom="image_picker_42.jpg", **champs):
        return self.c.patch("/api/user/", {"first_name": "Serge", "fidele.phone": "+2250709862000",
                                           "fidele.photo": SimpleUploadedFile(nom, contenu, content_type="image/jpeg"), **champs},
                            format="multipart")

    def test_photo_nettoyee_et_ancienne_supprimee_apres_succes(self):
        r = self.envoyer(_jpeg())
        self.assertEqual(r.status_code, 200, r.content)
        self.f.refresh_from_db()
        premiere = self.f.photo.name
        self.assertRegex(premiere, r"abmci/fideles/[0-9a-f]{32}\.jpg$")  # nom aléatoire
        with Image.open(self.f.photo.path) as img:
            self.assertEqual(img.size, (1600, 1200))  # réorientée (EXIF 6) puis réduite à 1 600 px
            self.assertFalse(img.getexif())  # aucune métadonnée (ni GPS)
        self.assertEqual(r.json()["fidele"]["phone"], "+2250709862000")
        with self.captureOnCommitCallbacks(execute=True):  # suppression après validation de la transaction
            r = self.envoyer(_jpeg(800, 600, gps=False))
        self.assertEqual(r.status_code, 200, r.content)
        self.f.refresh_from_db()
        self.assertNotEqual(self.f.photo.name, premiere)
        self.assertFalse(self.f.photo.storage.exists(premiere))  # ancienne retirée après succès

    def test_faux_fichiers_refuses_en_json(self):
        r = self.envoyer(b"<?php system($_GET['c']); ?>", nom="photo.jpg")
        self.assertEqual(r.status_code, 400)
        self.assertIn("photo", r.json()["fidele"])
        gif = io.BytesIO()
        Image.new("RGB", (10, 10)).save(gif, "GIF")
        r = self.envoyer(gif.getvalue(), nom="photo.gif")
        self.assertEqual(r.status_code, 400)

    def test_stockage_non_inscriptible_503_json_ancienne_photo_conservee(self):
        self.assertEqual(self.envoyer(_jpeg(800, 600)).status_code, 200)
        self.f.refresh_from_db()
        ancienne = self.f.photo.name
        with mock.patch("django.core.files.storage.FileSystemStorage._save", side_effect=PermissionError(13, "Permission denied")):
            r = self.envoyer(_jpeg(800, 600), first_name="Modifié")
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r["Content-Type"], "application/json")
        self.assertEqual(r.json()["detail"], "Le fichier n'a pas pu être enregistré pour le moment. Réessayez plus tard.")
        self.f.refresh_from_db()
        self.u.refresh_from_db()
        self.assertEqual((self.f.photo.name, self.u.first_name), (ancienne, "Serge"))  # rien d'enregistré à moitié
        self.assertTrue(self.f.photo.storage.exists(ancienne))

    def test_erreur_imprevue_500_json_avec_reference(self):
        with mock.patch("api.serializers.UserProfileSerializer.update", side_effect=RuntimeError("secret interne")):
            r = self.c.patch("/api/user/", {"first_name": "X"}, format="json")
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r.json()["detail"], "Une erreur est survenue de notre côté. Réessayez dans un instant.")
        self.assertRegex(r.json()["reference"], r"^[0-9a-f]{10}$")
        self.assertNotIn("secret", r.content.decode())

    def test_handler500_json_pour_l_api(self):
        from django.test import RequestFactory

        from abmci.erreurs_api import erreur_serveur
        r = erreur_serveur(RequestFactory().get("/api/autre/"))
        self.assertEqual((r.status_code, r["Content-Type"]), (500, "application/json"))
