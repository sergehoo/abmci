"""Lot 05 : portail communautaire web — API publique, SEO rendu serveur, non-indexation du privé,
espace membre (carte, invitations) et administration des pages."""
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.gis.geos import Point
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from event.models import Evenement
from fidele.models import BibleVerse, BibleVersion
from formation.models import Formation, FormationSession
from rbac.models import AccessRole, FeatureFlag, RoleAssignment

from .models import Invitation, PagePortail

DIST = Path(tempfile.mkdtemp(prefix="abmci-portail-dist-"))
MEDIA = tempfile.mkdtemp(prefix="abmci-portail-media-")  # QR codes générés à l'enregistrement des événements
(DIST / "assets").mkdir()
(DIST / "assets" / "app.js").write_text("console.log(1)")
(DIST / "index.html").write_text(
    "<!doctype html><html><head><!--portail:head--><title>ABMCI</title><!--/portail:head--></head>"
    '<body><div id="root"><!--portail:ssr--></div></body></html>')


def tearDownModule():
    shutil.rmtree(DIST, ignore_errors=True)
    shutil.rmtree(MEDIA, ignore_errors=True)


@override_settings(PORTAIL_DIST_DIR=DIST, MEDIA_ROOT=MEDIA)
class Base(TestCase):
    def setUp(self):
        FeatureFlag.objects.filter(code="portail").update(enabled=True)
        self.cocody = make_eglise("ABMCI Cocody")
        self.cocody.ville, self.cocody.pasteur = "Abidjan", "Jean Kouadio"
        self.cocody.location = Point(-3.98, 5.35, srid=4326)
        self.cocody.save()
        self.bouake = make_eglise("ABMCI Bouaké")
        self.bouake.location = Point(-5.03, 7.69, srid=4326)
        self.bouake.save()
        demain = timezone.now() + timedelta(days=1)
        self.publie = Evenement.objects.create(titre="Culte de louange", eglise=self.cocody, lieu="Temple",
                                               description="Ouvert à tous", date_debut=demain,
                                               date_fin=demain + timedelta(hours=2), public=True)
        self.prive = Evenement.objects.create(titre="Réunion du conseil", eglise=self.cocody, lieu="Bureau",
                                              description="Interne", date_debut=demain,
                                              date_fin=demain + timedelta(hours=1))
        self.anonyme = APIClient()

    def membre(self, nom="awa", eglise=None):
        u = make_user(nom)
        u.first_name, u.last_name = "Awa Marie", "Koné"
        u.save()
        f = fidele_of(u)
        f.eglise = eglise or self.cocody
        f.save()
        return u.__class__.objects.get(pk=u.pk)


class ApiPubliqueTests(Base):
    def test_seuls_les_evenements_publies_sont_exposes(self):
        r = self.anonyme.get(reverse("portail:evenements"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([e["titre"] for e in r.json()["results"]], ["Culte de louange"])
        self.assertEqual(self.anonyme.get(reverse("portail:evenement", args=[self.prive.code])).status_code, 404)
        detail = self.anonyme.get(reverse("portail:evenement", args=[self.publie.code])).json()
        self.assertEqual(detail["description"], "Ouvert à tous")
        self.assertIn("public", r["Cache-Control"])
        self.assertEqual(r["X-Robots-Tag"], "noindex")

    def test_occurrence_herite_de_la_publication_de_sa_serie(self):
        debut = timezone.now() + timedelta(days=8)
        Evenement.objects.create(titre="Culte de louange", eglise=self.cocody, lieu="Temple", description="",
                                 date_debut=debut, date_fin=debut + timedelta(hours=2), parent=self.publie)
        r = self.anonyme.get(reverse("portail:evenements"))
        self.assertEqual(r.json()["count"], 2)

    def test_accueil_sans_donnee_personnelle(self):
        self.membre()
        r = self.anonyme.get(reverse("portail:accueil"))
        self.assertEqual(r.status_code, 200)
        corps = r.content.decode()
        self.assertNotIn("awa@example.com", corps)
        self.assertNotIn("Réunion du conseil", corps)
        self.assertEqual(r.json()["chiffres"]["assemblees"], 2)

    def test_assemblees_proches_triees_par_distance(self):
        r = self.anonyme.get(reverse("portail:assemblees"), {"lat": 5.36, "lng": -4.0})
        noms = [a["nom"] for a in r.json()]
        self.assertEqual(noms[0], "ABMCI Cocody")
        self.assertLess(r.json()[0]["distance_km"], 5)
        self.assertEqual(self.anonyme.get(reverse("portail:assemblees"), {"q": "bouak"}).json()[0]["nom"],
                         "ABMCI Bouaké")

    def test_formations_actives_et_sessions_ouvertes(self):
        f = Formation.objects.create(slug="disciples", nom="École des disciples", description="Les bases")
        Formation.objects.create(slug="ancienne", nom="Ancienne", actif=False)
        FormationSession.objects.create(formation=f, nom="Promo 2027", date_debut=timezone.localdate() + timedelta(days=30),
                                        capacite_max=25)
        r = self.anonyme.get(reverse("portail:formations")).json()
        self.assertEqual([x["slug"] for x in r], ["disciples"])
        self.assertEqual(r[0]["prochaine_session"]["places_restantes"], 25)
        self.assertEqual(self.anonyme.get(reverse("portail:formation", args=["ancienne"])).status_code, 404)

    def test_bible_livres_et_chapitre(self):
        # Fiche LSG du catalogue de référence (migration bible 0003), complétée pour le test
        v = BibleVersion.objects.update_or_create(code="LSG", defaults={"name": "Louis Segond", "total_verses": 3,
                                                                         "publiee": True})[0]
        for n, livre, ch in [(1, "Genèse", 1), (2, "Genèse", 2), (1, "Exode", 1)]:
            BibleVerse.objects.create(version=v, book=livre, chapter=ch, verse=n, text=f"{livre} {ch}:{n}")
        livres = self.anonyme.get(reverse("portail:bible-livres", args=["LSG"])).json()
        self.assertEqual(livres, [{"livre": "Genèse", "chapitres": 2}, {"livre": "Exode", "chapitres": 1}])
        ch = self.anonyme.get(reverse("portail:bible-chapitre", args=["LSG", "Genèse", 2])).json()
        self.assertEqual(ch["versets"], [{"numero": 2, "texte": "Genèse 2:2"}])

    def test_fichier_agenda_ics(self):
        r = self.anonyme.get(reverse("portail:evenement-ics", args=[self.publie.code]))
        self.assertEqual(r["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn("SUMMARY:Culte de louange", r.content.decode())

    def test_portail_ferme_par_feature_flag(self):
        FeatureFlag.objects.filter(code="portail").update(enabled=False)
        self.assertEqual(self.anonyme.get(reverse("portail:accueil")).status_code, 404)
        self.assertEqual(self.anonyme.get("/portail/").status_code, 404)
        robots = self.anonyme.get("/robots.txt").content.decode()
        self.assertIn("Disallow: /\n", robots)
        # Pages légales déclarées sur Google Play : lisibles par les robots même portail fermé
        self.assertIn("Allow: /fidele/politique/\n", robots)
        self.assertIn("Allow: /fidele/safety-policy/\n", robots)
        # Aperçu réservé aux responsables Communication, jamais mis en cache
        admin = self.membre("comm")
        RoleAssignment.objects.create(user=admin, role=AccessRole.objects.get(code="admin_national"))
        c = APIClient()
        c.force_login(admin)
        r = c.get(reverse("portail:accueil"))
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["apercu"])
        self.assertIn("no-cache", r["Cache-Control"])
        self.assertIn("noindex", c.get("/portail/").content.decode())


class SeoTests(Base):
    def test_meta_et_prerendu_d_un_evenement(self):
        r = self.anonyme.get(f"/portail/evenements/{self.publie.code}")
        html = r.content.decode()
        self.assertEqual(r.status_code, 200)
        self.assertIn("<title>Culte de louange · ABMCI</title>", html)
        self.assertIn('property="og:title" content="Culte de louange"', html)
        self.assertIn(f'rel="canonical" href="http://testserver/portail/evenements/{self.publie.code}"', html)
        self.assertIn('"@type": "Event"', html)
        self.assertIn('<main class="prerendu"><h1>Culte de louange</h1>', html)
        self.assertIn('content="index, follow"', html)

    def test_contenu_echappe(self):
        self.publie.titre = '</title><script>alert(1)</script>'
        self.publie.description = "</script><img src=x onerror=alert(2)>"
        self.publie.save()
        html = self.anonyme.get(f"/portail/evenements/{self.publie.code}").content.decode()
        self.assertNotIn("<script>alert(1)", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("\\u003c/script\\u003e", html)  # JSON-LD

    def test_evenement_non_publie_introuvable_et_non_indexe(self):
        r = self.anonyme.get(f"/portail/evenements/{self.prive.code}")
        self.assertEqual(r.status_code, 404)
        self.assertNotIn("Réunion du conseil", r.content.decode())
        self.assertEqual(r["X-Robots-Tag"], "noindex, nofollow")

    def test_pages_privees_non_indexees(self):
        for chemin in ("/portail/espace", "/portail/espace/carte", "/portail/connexion", "/portail/inscription",
                       "/portail/mot-de-passe-oublie"):
            r = self.anonyme.get(chemin)
            self.assertEqual(r.status_code, 200, chemin)
            self.assertIn('content="noindex, nofollow"', r.content.decode())
            self.assertNotIn('rel="canonical"', r.content.decode())
        robots = self.anonyme.get("/robots.txt").content.decode()
        for regle in ("Disallow: /portail/espace", "Disallow: /portail/connexion", "Disallow: /portail/inscription",
                      "Disallow: /portail/mot-de-passe-oublie", "Allow: /portail/",
                      "Sitemap: http://testserver/portail/sitemap.xml", "Allow: /fidele/politique/",
                      "Allow: /fidele/safety-policy/"):
            self.assertIn(regle, robots)
        self.assertEqual(self.anonyme.get("/console/")["X-Robots-Tag"], "noindex, nofollow")

    def test_sitemap_ne_liste_que_le_public(self):
        PagePortail.objects.create(slug="qui-sommes-nous", titre="Qui sommes-nous", publiee=True)
        PagePortail.objects.create(slug="brouillon", titre="Brouillon")
        xml = self.anonyme.get("/portail/sitemap.xml").content.decode()
        self.assertIn(f"/portail/evenements/{self.publie.code}</loc>", xml)
        self.assertNotIn(self.prive.code, xml)
        self.assertIn("/portail/decouvrir/qui-sommes-nous</loc>", xml)
        self.assertNotIn("brouillon", xml)

    def test_page_decouvrir_rendue_en_texte(self):
        PagePortail.objects.create(slug="histoire", titre="Notre histoire", publiee=True,
                                   contenu="## Les débuts\n\nFondée à Abidjan.\n\n<b>gras</b>")
        html = self.anonyme.get("/portail/decouvrir/histoire").content.decode()
        self.assertIn("<h2>Les débuts</h2><p>Fondée à Abidjan.</p><p>&lt;b&gt;gras&lt;/b&gt;</p>", html)

    def test_fichiers_de_la_build_et_traversee(self):
        r = self.anonyme.get("/portail/assets/app.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("immutable", r["Cache-Control"])
        self.assertEqual(self.anonyme.get("/portail/absent.js").status_code, 404)
        self.assertEqual(self.anonyme.get("/portail/..%2F..%2Fsettings.py").status_code, 404)


class EspaceMembreTests(Base):
    def test_connexion_session_puis_carte(self):
        self.membre()
        c = APIClient(enforce_csrf_checks=True)
        c.get(reverse("portail:csrf"))
        jeton = c.cookies["csrftoken"].value
        r = c.post(reverse("portail:connexion"), {"email": "awa@example.com", "password": "Motdepasse-test-1"},
                   format="json", HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["membre"]["eglise"]["nom"], "ABMCI Cocody")
        carte = c.get(reverse("portail:carte"))
        self.assertTrue(carte.json()["qr"].startswith("ALC1:"))
        self.assertIn("no-cache", carte["Cache-Control"])
        self.assertEqual(carte["X-Robots-Tag"], "noindex, nofollow")

    def test_mauvais_mot_de_passe_et_carte_anonyme(self):
        self.membre()
        r = self.anonyme.post(reverse("portail:connexion"), {"email": "awa@example.com", "password": "faux"},
                              format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.anonyme.get(reverse("portail:carte")).status_code, 403)
        self.assertIsNone(self.anonyme.get(reverse("portail:session")).json()["membre"])

    def _csrf(self):
        c = APIClient(enforce_csrf_checks=True)
        c.get(reverse("portail:csrf"))
        return c, c.cookies["csrftoken"].value

    def test_inscription_web_envoie_la_verification_sans_connecter(self):
        from django.core import mail
        from fidele.models import Location
        Location.objects.get_or_create(pk=1, defaults={"name": "Abidjan", "type": None})  # présente en production
        c, jeton = self._csrf()
        donnees = {"email": "nouveau@example.com", "password1": "Portail-test-2026!", "password2": "Portail-test-2026!",
                   "first_name": "Koffi", "last_name": "Yao", "birthdate": "1990-04-12", "eglise": self.cocody.pk}
        self.assertEqual(c.post(reverse("portail:inscription"), donnees, format="json").status_code, 403)  # sans CSRF
        r = c.post(reverse("portail:inscription"), donnees, format="json", HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(r.status_code, 201, r.content)
        u = get_user_model().objects.get(email="nouveau@example.com")
        self.assertEqual((u.first_name, u.fidele.eglise_id), ("Koffi", self.cocody.pk))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("nouveau@example.com", mail.outbox[0].to)
        self.assertIsNone(c.get(reverse("portail:session")).json()["membre"])  # pas de connexion automatique
        # Le lien reçu ouvre la page de confirmation habillée ; la confirmation active l'adresse
        import re
        from allauth.account.models import EmailAddress
        lien = re.search(r"https?://[^/\s]+(/accounts/confirm-email/[^\s]+/)", mail.outbox[0].body).group(1)
        page = self.client.get(lien)
        self.assertContains(page, "Confirmer mon adresse")
        self.assertNotContains(page, "Menu")
        self.client.post(lien)
        self.assertTrue(EmailAddress.objects.get(email="nouveau@example.com").verified)
        self.assertContains(self.client.get("/accounts/confirm-email/inconnu/"), "a expiré ou n'est pas valide")
        # Même adresse (même non vérifiée, casse différente) : refus explicite, aucun second compte
        r = c.post(reverse("portail:inscription"), {**donnees, "email": "Nouveau@Example.com"}, format="json",
                   HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(r.status_code, 400)
        self.assertIn("email", r.json())
        self.assertEqual(get_user_model().objects.filter(email__iexact="nouveau@example.com").count(), 1)
        # Même règle pour l'inscription depuis l'application (API mobile)
        r = APIClient().post("/api/auth/registration/", {**donnees, "eglise": None}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("email", r.json())

    def test_inscription_refusee_portail_ferme_et_donnees_invalides(self):
        c, jeton = self._csrf()
        r = c.post(reverse("portail:inscription"), {"email": "x@example.com", "password1": "court",
                                                    "password2": "autre"}, format="json", HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(r.status_code, 400)
        self.assertIn("birthdate", r.json())
        FeatureFlag.objects.filter(code="portail").update(enabled=False)
        r = c.post(reverse("portail:inscription"), {"email": "x@example.com"}, format="json", HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual(r.status_code, 403)

    def test_mot_de_passe_oublie_sans_enumeration(self):
        from django.core import mail
        self.membre()
        c, jeton = self._csrf()
        connu = c.post(reverse("portail:mot-de-passe-oublie"), {"email": "awa@example.com"}, format="json",
                       HTTP_X_CSRFTOKEN=jeton)
        inconnu = c.post(reverse("portail:mot-de-passe-oublie"), {"email": "personne@example.com"}, format="json",
                         HTTP_X_CSRFTOKEN=jeton)
        self.assertEqual((connu.status_code, inconnu.status_code), (200, 200))
        self.assertEqual(connu.json(), inconnu.json())
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["awa@example.com"])
        self.assertIn("/auth/password/reset/confirm/", mail.outbox[0].body)

    def test_invitation_digitale(self):
        u = self.membre()
        c = APIClient()
        c.force_login(u)
        r = c.post(reverse("portail:invitations"), {"evenement": self.publie.code, "message": "Viens !"}, format="json")
        self.assertEqual(r.status_code, 201)
        jeton = r.json()["jeton"]
        self.assertTrue(r.json()["url"].endswith(f"/portail/i/{jeton}"))
        # Un événement non publié ne peut pas servir d'invitation
        self.assertEqual(c.post(reverse("portail:invitations"), {"evenement": self.prive.code}, format="json")
                         .status_code, 400)
        vue = self.anonyme.get(reverse("portail:invitation-publique", args=[jeton])).json()
        self.assertEqual(vue["prenom"], "Awa")
        self.assertEqual(vue["evenement"]["titre"], "Culte de louange")
        self.assertNotIn("Koné", str(vue))
        self.assertEqual(Invitation.objects.get(jeton=jeton).vues, 1)
        html = self.anonyme.get(f"/portail/i/{jeton}").content.decode()
        self.assertIn("Awa vous invite : Culte de louange", html)
        self.assertIn('content="noindex, nofollow"', html)
        # Désactivation par l'auteur
        self.assertEqual(c.delete(reverse("portail:invitation", args=[jeton])).status_code, 204)
        self.assertEqual(self.anonyme.get(reverse("portail:invitation-publique", args=[jeton])).status_code, 404)

    def test_invitation_depuis_le_mobile_jwt(self):
        u = self.membre()
        c = APIClient()
        c.force_authenticate(u)
        self.assertEqual(c.post(reverse("portail:invitations"), {}, format="json").status_code, 201)


class ConsolePagesTests(Base):
    def test_admin_national_gere_les_pages(self):
        admin = self.membre("national")
        RoleAssignment.objects.create(user=admin, role=AccessRole.objects.get(code="admin_national"))
        c = APIClient()
        c.force_login(admin)
        r = c.post(reverse("console:portail-pages"), {"slug": "nos-valeurs", "titre": "Nos valeurs",
                                                      "contenu": "Texte", "publiee": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.anonyme.get(reverse("portail:page", args=["nos-valeurs"])).json()["contenu"], "Texte")
        r = c.patch(reverse("console:portail-page", args=[r.json()["id"]]), {"publiee": False}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.anonyme.get(reverse("portail:page", args=["nos-valeurs"])).status_code, 404)

    def test_admin_local_ne_modifie_pas_les_pages_nationales(self):
        local = self.membre("local")
        RoleAssignment.objects.create(user=local, role=AccessRole.objects.get(code="admin_local"), eglise=self.cocody)
        c = APIClient()
        c.force_login(local)
        self.assertEqual(c.get(reverse("console:portail-pages")).status_code, 200)
        r = c.post(reverse("console:portail-pages"), {"slug": "x", "titre": "X"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_slug_valide(self):
        admin = self.membre("national")
        RoleAssignment.objects.create(user=admin, role=AccessRole.objects.get(code="admin_national"))
        c = APIClient()
        c.force_login(admin)
        r = c.post(reverse("console:portail-pages"), {"slug": "Mauvais Slug", "titre": "X"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_publication_d_un_evenement_depuis_la_console(self):
        admin = self.membre("evt")
        RoleAssignment.objects.create(user=admin, role=AccessRole.objects.get(code="admin_local"), eglise=self.cocody)
        c = APIClient()
        c.force_login(admin)
        r = c.patch(reverse("console:evenement", args=[self.prive.pk]), {"public": True}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["public"])
        self.assertEqual(self.anonyme.get(reverse("portail:evenement", args=[self.prive.code])).status_code, 200)
