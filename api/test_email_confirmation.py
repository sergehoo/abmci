"""E-mail de confirmation d'adresse : inscription (app mobile) et renvoi, en HTML et en texte."""
import re

from allauth.account import app_settings
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from abmci.factories import ensure_reference_data


@override_settings(URL_PUBLIQUE="https://exemple.test")
class EmailConfirmationTests(TestCase):
    def setUp(self):
        cache.clear()
        ensure_reference_data()
        self.client = APIClient()
        r = self.client.post("/api/auth/registration/", {
            "email": "awa.kone@example.com", "password1": "Motdepasse-test-1", "password2": "Motdepasse-test-1",
            "first_name": "Awa", "last_name": "N'Guessan", "birthdate": "2000-06-14"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)

    def verifier(self, message):
        html = message.alternatives[0][0]
        self.assertEqual(message.subject, "[Alliance Connect] Confirmez votre adresse email")
        self.assertEqual(message.to, ["awa.kone@example.com"])
        for corps in (html, message.body):
            for provisoire in ("Rue de la Foi", "Adresse :", "via.placeholder", "example.com!", "Hello", "{%", "{{"):
                self.assertNotIn(provisoire, corps)
            self.assertIn("valable 3 jours", corps)
        self.assertEqual(app_settings.EMAIL_CONFIRMATION_EXPIRE_DAYS, 3)
        # Texte brut : pas d'échappement HTML du nom ; HTML : nom échappé.
        self.assertIn("Bonjour Awa N'Guessan,", message.body)
        self.assertIn("Awa N&#x27;Guessan", html)
        # Images : adresses absolues uniquement.
        images = re.findall(r'<img src="([^"]+)"', html)
        self.assertEqual(images, ["https://exemple.test/static/invitations/logo-abmci-160.png"])
        lien = re.search(r"https?://\S+", message.body).group()
        self.assertEqual(html.count(f'href="{lien}"'), 2)
        return lien

    def test_inscription(self):
        self.assertEqual(len(mail.outbox), 1)
        lien = self.verifier(mail.outbox[0])
        self.assertEqual(self.client.get(lien.split("testserver", 1)[1]).status_code, 200)

    def test_renvoi(self):
        cache.clear()  # limite anti-abus d'allauth entre deux envois
        r = self.client.post("/api/auth/registration/resend-email/", {"email": "awa.kone@example.com"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(mail.outbox), 2)
        self.verifier(mail.outbox[1])
