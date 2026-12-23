"""Invitations et mobilisation : ciblage, envois (push / e-mail), réponses, rappels, liens publics, pass, pointage
sans application, rattachement, import, console et agenda."""
import io
from datetime import time, timedelta
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from communaute.models import Adhesion, Groupe
from event.models import Evenement, ParticipationEvenement
from fidele.models import Department, Device
from rbac.models import AccessRole, RoleAssignment

from . import ciblage, envoi, liens, pointage, services, spirituel
from .models import (CampagneInvitation, CibleInvitation, EnvoiInvitation, InviteExterne, Invitation,
                     ParametresMobilisation, PresenceExterne)

S, T = Invitation.Statut, EnvoiInvitation.Type


def evenement(eglise, debut_dans=timedelta(days=10), duree=timedelta(hours=3), **kw):
    debut = timezone.now() + debut_dans
    return Evenement.objects.create(titre=kw.pop("titre", "Convention de la moisson"), lieu="Cathédrale",
                                    description="Trois jours de Parole", eglise=eglise, date_debut=debut,
                                    date_fin=debut + duree, **kw)


def membre(nom, eglise, **kw):
    u = make_user(nom, email=f"{nom}@exemple.test")
    f = fidele_of(u)
    f.eglise = eglise
    for k, v in kw.items():
        setattr(f, k, v)
    f.save()
    return f


def role(user, *perms, eglise=None, code=None):
    r = AccessRole.objects.create(code=code or f"r-{user.username}", name="Test",
                                  portee="assemblee" if eglise else "national", permissions=list(perms))
    RoleAssignment.objects.create(user=user, role=r, eglise=eglise)
    return user


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
                   DEFAULT_FROM_EMAIL="ne-pas-repondre@abmci.test", URL_PUBLIQUE="https://abmci.test")
class Base(TestCase):
    def setUp(self):
        cache.clear()
        p = ParametresMobilisation.courant()
        p.silence_debut = p.silence_fin = time(0, 0)  # plage silencieuse désactivée (sauf test dédié)
        p.save()
        self.a, self.b = make_eglise("Plateau"), make_eglise("Yopougon")
        self.dept = Department.objects.create(name="Chorale")
        self.m1 = membre("awa", self.a, departement=self.dept)
        self.m2 = membre("koffi", self.a)
        self.m3 = membre("yao", self.b)
        self.inactif = membre("inactif", self.a)
        self.inactif.user.is_active = False
        self.inactif.user.save()
        self.groupe = Groupe.objects.create(nom="Jeunesse", eglise=self.a)
        for f in (self.m1, self.m2):
            Adhesion.objects.create(groupe=self.groupe, user=f.user)
        self.resp = role(make_user("resp", staff=True), "evenements.view", "evenements.update", "evenements.export",
                         eglise=self.a)
        self.national = role(make_user("national", staff=True), "evenements.view", "evenements.update",
                             "evenements.export")
        self.ev = evenement(self.a)
        self.console = APIClient()
        self.console.force_login(self.resp)

    def campagne(self, cibles, **kw):
        c = CampagneInvitation.objects.create(evenement=self.ev, titre="Invitation · {evenement}",
                                              message="Bien-aimé(e) {prenom}, venez à {evenement} le {date}.", **kw)
        norm, err = ciblage.normaliser(cibles)
        self.assertEqual(err, [])
        services.enregistrer_cibles(c, norm)
        return c

    def grants(self, user):
        from rbac.services import resolve_grants
        return resolve_grants(user)

    def valider_et_envoyer(self, c, user=None):
        with self.captureOnCommitCallbacks(execute=True), mock.patch("invitations.services.declencher"):
            n = services.valider(c, user or self.resp, self.grants(user or self.resp))
        envoi.traiter()
        return n


class CiblageTests(Base):
    def test_ciblage_multiple_deduplication_et_perimetre(self):
        x = InviteExterne.objects.create(email="Invite@Exemple.org", prenom="Paul")
        dejà_membre = InviteExterne.objects.create(email="koffi@exemple.test")
        cibles, err = ciblage.normaliser([
            {"type": "assemblee", "id": self.a.pk}, {"type": "groupe", "id": self.groupe.pk},
            {"type": "individu", "id": self.m1.pk}, {"type": "assemblee", "id": self.b.pk},
            {"type": "departement", "id": self.dept.pk}, {"type": "communaute"},
            {"type": "externe", "id": x.pk}, {"type": "externe", "id": dejà_membre.pk},
            {"type": "groupe", "id": self.groupe.pk}, {"type": "inconnu", "id": 1}])
        self.assertEqual(len(err), 1)
        r = ciblage.apercu(cibles, self.grants(self.resp))
        # Périmètre de Plateau : awa et koffi (l'inactif et yao, de Yopougon, exclus) + 1 externe
        self.assertEqual((r["membres"], r["externes"], r["externes_deja_membres"]), (2, 1, 1))
        self.assertGreater(r["hors_perimetre"], 0)
        self.assertGreater(r["doublons"], 0)
        self.assertEqual(x.email, "invite@exemple.org")  # normalisée
        national = ciblage.apercu(cibles, self.grants(self.national))
        self.assertEqual(national["membres"], 5)  # toute la communauté : yao et les deux responsables compris

    def test_console_droits_et_perimetre(self):
        ev_b = evenement(self.b)
        self.assertEqual(self.console.get(f"/api/v2/console/evenements/{ev_b.pk}/invitations/").status_code, 404)
        lecteur = role(make_user("lecteur", staff=True), "evenements.view", eglise=self.a, code="lect")
        api = APIClient()
        api.force_login(lecteur)
        self.assertEqual(api.put(f"/api/v2/console/evenements/{self.ev.pk}/invitations/", {"acces": "public"},
                                 format="json").status_code, 403)
        self.assertEqual(self.console.put("/api/v2/console/invitations/parametres/", {"max_par_jour": 5},
                                          format="json").status_code, 403)
        r = self.console.put(f"/api/v2/console/evenements/{self.ev.pk}/invitations/", {
            "acces": "invitation", "cibles": [{"type": "groupe", "id": self.groupe.pk}],
            "versets": ["Inexistant 99:99"]}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("versets", r.json())


class EnvoiTests(Base):
    def test_validation_push_membres_et_email_externes(self):
        x = InviteExterne.objects.create(email="paul@exemple.org", prenom="Paul")
        c = self.campagne([{"type": "groupe", "id": self.groupe.pk}, {"type": "externe", "id": x.pk}],
                          versets=[{"reference": "Jean 4:35", "texte": "Levez les yeux", "cle": "JHN.4.35"}])
        with mock.patch("invitations.envoi.pousser", return_value={}) as push:
            self.assertEqual(self.valider_et_envoyer(c), 3)
        destinataires = {u for u, _c in push.call_args.args[0]}
        self.assertEqual(destinataires, {self.m1.user_id, self.m2.user_id})
        donnees = push.call_args.args[0][0][1]["data"]
        self.assertEqual((donnees["type"], donnees["actions"], donnees["envoi"]), ("invitation", "1", "invitation"))
        self.assertIn("Levez les yeux", donnees["verset"])
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["paul@exemple.org"])
        self.assertIn("List-Unsubscribe", m.extra_headers)
        html = m.alternatives[0][0]
        self.assertIn("Convention de la moisson", html)
        self.assertIn("Levez les yeux", html)
        self.assertIn("choix=acceptee", html)
        self.assertNotIn("Bonjour Paul", html)  # le message salue déjà l'invité ({prenom}) : une seule salutation
        inv_x = Invitation.objects.get(externe=x)
        self.assertEqual(inv_x.statut, S.EN_ATTENTE)  # aucune réponse sur simple envoi / ouverture
        self.assertIsNotNone(inv_x.envoyee_le)
        c.refresh_from_db()
        self.assertEqual(c.statut, CampagneInvitation.Statut.ENVOYEE)
        self.assertTrue(EnvoiInvitation.objects.filter(invitation=inv_x, type=T.RELANCE, canal="email").exists())
        # Revalidation : aucun doublon
        with mock.patch("invitations.envoi.pousser", return_value={}) as push2:
            self.assertEqual(self.valider_et_envoyer(c), 0)
        push2.assert_not_called()
        self.assertEqual(len(mail.outbox), 1)

    def test_messages_fcm_selon_la_version(self):
        c = self.campagne([{"type": "individu", "id": self.m1.pk}])
        inv = Invitation.objects.create(campagne=c, evenement=self.ev, fidele=self.m1)
        e = EnvoiInvitation.objects.create(invitation=inv, type=T.INVITATION, cle="invitation", prevu_le=timezone.now())
        contenu = envoi.contenu(e)
        appareils = [Device(user=self.m1.user, token="neuf", platform="android", app_version="1.14.0+32"),
                     Device(user=self.m1.user, token="ancien", platform="android"),
                     Device(user=self.m1.user, token="iphone", platform="ios", app_version="1.14.0")]
        neuf, ancien, iphone = envoi._messages(self.m1.user_id, appareils, contenu)
        self.assertIsNone(neuf.notification)  # données seules : l'application affiche visuel et actions
        self.assertEqual(neuf.data["afficher"], "1")
        self.assertIsNotNone(ancien.notification)  # 1.13.0 : notification classique
        self.assertEqual(iphone.apns.payload.aps.category, "INVITATION")
        sujet, = envoi._messages(self.m1.user_id, [], contenu)
        self.assertEqual(sujet.topic, f"user_{self.m1.user_id}")


class ReponsesEtRappelsTests(Base):
    def setUp(self):
        super().setUp()
        self.c = self.campagne([{"type": "individu", "id": self.m1.pk}])
        with mock.patch("invitations.envoi.pousser", return_value={}):
            self.valider_et_envoyer(self.c)
        self.inv = Invitation.objects.get(fidele=self.m1)
        self.api = APIClient()
        self.api.force_authenticate(self.m1.user)

    def prevus(self, type_):
        return EnvoiInvitation.objects.filter(invitation=self.inv, type=type_, statut="prevu").count()

    def test_accepter_peut_etre_decliner(self):
        self.assertEqual(self.api.get("/api/v2/invitations/compteur/").json()["en_attente"], 1)
        r = self.api.post(f"/api/v2/invitations/{self.inv.pk}/reponse/", {"statut": "acceptee"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["inscrit"])
        self.assertFalse(r.json()["present"])  # acceptée ≠ présence
        self.assertEqual(self.prevus(T.RAPPEL), 5)  # J-7, J-3, J-1, H-3, H-30
        self.assertEqual(self.prevus(T.RELANCE), 0)
        self.api.post(f"/api/v2/invitations/{self.inv.pk}/reponse/", {"statut": "acceptee"}, format="json")
        self.assertEqual(Invitation.objects.get(pk=self.inv.pk).reponses, 1)  # double clic : sans effet
        self.api.post(f"/api/v2/invitations/{self.inv.pk}/reponse/", {"statut": "peut_etre"}, format="json")
        self.assertEqual((self.prevus(T.RAPPEL), self.prevus(T.PEUT_ETRE)), (0, 1))
        self.assertFalse(ParticipationEvenement.objects.filter(fidele=self.m1, evenement=self.ev).exists())
        self.api.post(f"/api/v2/invitations/{self.inv.pk}/reponse/", {"statut": "declinee"}, format="json")
        self.assertEqual(EnvoiInvitation.objects.filter(invitation=self.inv, statut="prevu").count(), 0)
        absente = self.api.get("/api/v2/invitations/99999/")
        self.assertEqual((absente.status_code, absente.json()["detail"]),
                         (404, "Cette invitation n'existe pas ou ne vous est pas destinée."))
        autre = APIClient()
        autre.force_authenticate(self.m2.user)
        self.assertEqual(autre.post(f"/api/v2/invitations/{self.inv.pk}/reponse/", {"statut": "acceptee"},
                                    format="json").status_code, 404)

    def test_plage_silencieuse_frequence_regroupement_presence(self):
        services.repondre(self.inv.pk, self.m1.user, S.ACCEPTEE)
        p = ParametresMobilisation.courant()
        p.silence_debut, p.silence_fin, p.max_par_jour = time(21, 30), time(7, 0), 1
        p.save()
        debut = self.ev.date_debut
        nuit = timezone.localtime(debut - timedelta(days=2)).replace(hour=23, minute=0)
        for i, e in enumerate(EnvoiInvitation.objects.filter(invitation=self.inv, type=T.RAPPEL).order_by("pk")):
            EnvoiInvitation.objects.filter(pk=e.pk).update(prevu_le=nuit - timedelta(minutes=10 * i))
        envoi.traiter(maintenant=nuit)
        rappels = EnvoiInvitation.objects.filter(invitation=self.inv, type=T.RAPPEL)
        self.assertEqual(rappels.filter(statut="ignore", motif__startswith="regroupé").count(), 4)
        reporte = rappels.get(statut="prevu")
        self.assertEqual(timezone.localtime(reporte.prevu_le).time(), time(7, 0))
        matin = timezone.localtime(reporte.prevu_le)
        envoi.traiter(maintenant=matin)
        reporte.refresh_from_db()
        self.assertEqual(reporte.statut, "envoye")
        # Fréquence maximale atteinte : une relance manuelle le même jour est reportée
        Invitation.objects.filter(pk=self.inv.pk).update(statut=S.EN_ATTENTE)
        services.planifier(self.inv, T.RELANCE_MANUELLE, "manuelle:test", matin)
        envoi.traiter(maintenant=matin + timedelta(minutes=5))
        self.assertIn("fréquence", EnvoiInvitation.objects.get(cle="manuelle:test").motif)
        # Présence confirmée : plus aucun rappel
        Invitation.objects.filter(pk=self.inv.pk).update(statut=S.ACCEPTEE)
        services.planifier(self.inv, T.RAPPEL, "rappel:test", matin + timedelta(days=1), details={"minutes": 30})
        pointage.marquer_present(self.ev, fidele=self.m1, methode="console")
        self.assertEqual(EnvoiInvitation.objects.get(cle="rappel:test").statut, "ignore")

    def test_modification_reprogramme_et_annulation(self):
        services.repondre(self.inv.pk, self.m1.user, S.ACCEPTEE)
        anciennes = set(EnvoiInvitation.objects.filter(invitation=self.inv, type=T.RAPPEL).values_list("cle", flat=True))
        with self.captureOnCommitCallbacks(execute=True), mock.patch("invitations.services.declencher"):
            self.ev.date_debut += timedelta(days=1)
            self.ev.date_fin += timedelta(days=1)
            self.ev.save()
        self.assertTrue(EnvoiInvitation.objects.filter(invitation=self.inv, type=T.MODIFICATION).exists())
        nouvelles = set(EnvoiInvitation.objects.filter(invitation=self.inv, type=T.RAPPEL, statut="prevu")
                        .values_list("cle", flat=True))
        self.assertTrue(nouvelles and not nouvelles & anciennes)
        with self.captureOnCommitCallbacks(execute=True), mock.patch("invitations.services.declencher"):
            self.assertEqual(services.annuler_campagne(self.c), 1)
        self.assertEqual(Invitation.objects.get(pk=self.inv.pk).statut, S.ANNULEE)
        self.assertTrue(EnvoiInvitation.objects.filter(invitation=self.inv, type=T.ANNULATION, statut="prevu").exists())
        with mock.patch("invitations.envoi.envoyer_annulation_directe") as directe, \
                mock.patch("invitations.courriel.envoyer_annulation_simple"), \
                self.captureOnCommitCallbacks(execute=True):
            Invitation.objects.filter(pk=self.inv.pk).update(statut=S.ACCEPTEE)
            self.ev.delete()
        self.assertEqual(directe.call_args.args[0][0][0], self.m1.user_id)


class ExternesTests(Base):
    def setUp(self):
        super().setUp()
        self.x = InviteExterne.objects.create(email="paul@exemple.org", prenom="Paul", nom="Kra",
                                              organisation="Mairie")
        self.c = self.campagne([{"type": "externe", "id": self.x.pk}])
        self.valider_et_envoyer(self.c)
        self.inv = Invitation.objects.get(externe=self.x)
        self.jeton = liens.jeton(self.inv)
        self.web = APIClient()

    def test_lien_public_get_sans_effet_post_explicite(self):
        r = self.web.get(f"/api/v2/invitations/publique/{self.jeton}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["invite"]["prenom"], "Paul")
        self.inv.refresh_from_db()
        self.assertEqual((self.inv.statut, self.inv.vue_le), (S.EN_ATTENTE, None))
        self.assertEqual(self.web.post(f"/api/v2/invitations/publique/{self.jeton}/vue/").status_code, 204)
        r = self.web.post(f"/api/v2/invitations/publique/{self.jeton}/reponse/", {"statut": "acceptee"}, format="json")
        self.assertEqual((r.status_code, r.json()["statut"]), (200, "acceptee"))
        self.assertTrue(r.json()["pass_disponible"])
        pdf = self.web.get(f"/api/v2/invitations/publique/{self.jeton}/pass.pdf")
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        ics = self.web.get(f"/api/v2/invitations/publique/{self.jeton}/calendrier.ics")
        self.assertIn(b"BEGIN:VEVENT", ics.content)
        self.assertEqual(self.web.get(f"/api/v2/invitations/publique/{self.jeton}x/").status_code, 410)
        liens.revoquer(self.inv)
        self.assertEqual(self.web.get(f"/api/v2/invitations/publique/{self.jeton}/").status_code, 410)

    def test_lien_expire_et_desinscription(self):
        self.web.post(f"/api/v2/invitations/publique/{self.jeton}/desinscription/",
                      "List-Unsubscribe=One-Click", content_type="application/x-www-form-urlencoded")
        self.x.refresh_from_db()
        self.assertIsNotNone(self.x.desinscrit_le)
        envoi.traiter(maintenant=timezone.now() + timedelta(days=1, hours=1))
        relance = EnvoiInvitation.objects.get(invitation=self.inv, cle="relance:1")
        self.assertEqual((relance.statut, relance.motif), ("ignore", "désinscrit des e-mails"))
        Evenement.objects.filter(pk=self.ev.pk).update(date_fin=timezone.now() - timedelta(days=8),
                                                       date_debut=timezone.now() - timedelta(days=8, hours=2))
        self.assertEqual(self.web.get(f"/api/v2/invitations/publique/{self.jeton}/").status_code, 410)

    def test_pass_accueil_pointage_unique(self):
        services.repondre_externe(self.inv, S.ACCEPTEE)
        Evenement.objects.filter(pk=self.ev.pk).update(date_debut=timezone.now() + timedelta(minutes=5),
                                                       date_fin=timezone.now() + timedelta(hours=2))
        contenu = liens.url_pass(self.inv)
        r = self.console.post(f"/api/v2/console/evenements/{self.ev.pk}/pointage/", {"contenu": contenu},
                              format="json").json()
        self.assertEqual((r["ok"], r["deja"], r["type"], r["nom"]), (True, False, "externe", "Paul Kra"))
        r2 = self.console.post(f"/api/v2/console/evenements/{self.ev.pk}/pointage/", {"contenu": contenu},
                               format="json").json()
        self.assertTrue(r2["deja"])
        self.assertEqual(PresenceExterne.objects.filter(externe=self.x).count(), 1)
        falsifie = self.console.post(f"/api/v2/console/evenements/{self.ev.pk}/pointage/",
                                     {"contenu": contenu[:-2] + "zz"}, format="json").json()
        self.assertFalse(falsifie["ok"])
        page = self.web.get(f"/pass/{liens.jeton_pass(self.inv)}")  # appareil photo : affichage, aucun pointage
        self.assertContains(page, "Paul Kra")
        # Rappels arrêtés après la présence
        self.assertFalse(EnvoiInvitation.objects.filter(invitation=self.inv, statut="prevu", type=T.RAPPEL).exists())

    def test_pointage_web_lien_et_code(self):
        Evenement.objects.filter(pk=self.ev.pk).update(date_debut=timezone.now() + timedelta(minutes=5),
                                                       date_fin=timezone.now() + timedelta(hours=2))
        code = self.ev.code
        self.assertEqual(self.web.get(f"/q/{code}")["Location"], f"/portail/presence/{code}")
        info = self.web.get(f"/api/v2/presence-web/{code}/").json()
        self.assertEqual(info["pointage"], "ouvert")
        r = self.web.post(f"/api/v2/presence-web/{code}/code/", {"email": "paul@exemple.org"}, format="json")
        self.assertEqual(r.status_code, 200)
        envoye = mail.outbox[-1].subject.rsplit(" ", 1)[-1]
        mauvais = self.web.post(f"/api/v2/presence-web/{code}/confirmer/",
                                {"email": "paul@exemple.org", "code": "000000" if envoye != "000000" else "111111"},
                                format="json")
        self.assertEqual(mauvais.json()["code"], "code_faux")
        ok = self.web.post(f"/api/v2/presence-web/{code}/confirmer/", {"email": "paul@exemple.org", "code": envoye},
                           format="json")
        self.assertEqual((ok.status_code, ok.json()["deja"]), (200, False))
        reutilise = self.web.post(f"/api/v2/presence-web/{code}/confirmer/",
                                  {"email": "paul@exemple.org", "code": envoye}, format="json")
        self.assertEqual(reutilise.json()["code"], "code_expire")  # usage unique
        par_lien = self.web.post(f"/api/v2/presence-web/{code}/confirmer/", {"jeton": self.jeton}, format="json")
        self.assertTrue(par_lien.json()["deja"])
        for _ in range(3):
            self.web.post(f"/api/v2/presence-web/{code}/code/", {"email": "autre@exemple.org"}, format="json")
        limite = self.web.post(f"/api/v2/presence-web/{code}/code/", {"email": "autre@exemple.org"}, format="json")
        self.assertEqual(limite.json()["code"], "limite")

    def test_sur_invitation_inconnu_sans_code_et_rattachement(self):
        CampagneInvitation.objects.filter(pk=self.c.pk).update(acces="invitation")
        Evenement.objects.filter(pk=self.ev.pk).update(date_debut=timezone.now() + timedelta(minutes=5),
                                                       date_fin=timezone.now() + timedelta(hours=2))
        avant = len(mail.outbox)
        self.web.post(f"/api/v2/presence-web/{self.ev.code}/code/", {"email": "inconnu@exemple.org"}, format="json")
        self.assertEqual(len(mail.outbox), avant)  # réponse identique, aucun code
        services.repondre_externe(self.inv, S.ACCEPTEE)
        pointage.marquer_present(self.ev, externe=self.x, invitation=self.inv, methode="pass")
        # Inscription ultérieure avec la même adresse, puis vérification de l'e-mail
        from allauth.account.models import EmailAddress
        from allauth.account.signals import email_confirmed
        u = make_user("paulkra", email="paul@exemple.org")
        adresse = EmailAddress.objects.create(user=u, email=u.email, verified=True, primary=True)
        email_confirmed.send(sender=EmailAddress, request=None, email_address=adresse)
        self.inv.refresh_from_db()
        self.assertEqual(self.inv.fidele.user_id, u.pk)
        self.assertTrue(ParticipationEvenement.objects.get(fidele=self.inv.fidele, evenement=self.ev).qr_code_scanned)
        app = APIClient()
        app.force_authenticate(u)
        self.assertEqual([i["id"] for i in app.get("/api/v2/invitations/?periode=toutes").json()], [self.inv.pk])


class AuthentificationTests(Base):
    def test_jeton_expire_401_et_session_du_portail(self):
        api = APIClient()
        api.credentials(HTTP_AUTHORIZATION="Bearer jeton.invalide.ou.expire")
        self.assertEqual(api.get("/api/v2/invitations/compteur/").status_code, 401)  # renouvellement côté application
        self.assertEqual(APIClient().get("/api/v2/invitations/compteur/").status_code, 401)
        portail = APIClient(enforce_csrf_checks=True)
        portail.force_login(self.m1.user)
        self.assertEqual(portail.get("/api/v2/invitations/compteur/").status_code, 200)
        self.assertEqual(portail.put("/api/v2/invitations/preferences/", {"rappels": False}, format="json").status_code,
                         403)  # écriture sans jeton CSRF refusée


class QrTests(Base):
    def test_qr_adresse_lu_par_l_ancienne_application(self):
        from event import presence
        ev = evenement(self.a, debut_dans=timedelta(minutes=5))
        self.assertEqual(presence.url_qr(ev), f"https://abmci.test/q/{ev.code}")
        dyn = presence.qr_dynamique(ev)["contenu"]
        self.assertEqual(presence.verifier_qr(dyn), ev.code)
        self.assertIn("/q/", dyn)
        api = APIClient()
        api.force_authenticate(self.m1.user)
        r = api.post(f"/api/scan-qr/https:/abmci.test/q/{ev.code}/")  # 1.13.0 : contenu brut dans le chemin
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(ParticipationEvenement.objects.get(fidele=self.m1, evenement=ev).qr_code_scanned)


class ImportEtConsoleTests(Base):
    def test_import_csv_et_excel(self):
        contenu = ("Prénom;Nom;E-mail;Téléphone;Organisation\nPaul;Kra;paul@exemple.org;+225 07 00;Mairie\n"
                   "Paul;Kra;PAUL@exemple.org;;\nX;Y;pas-une-adresse;;\nKoffi;;koffi@exemple.test;;\n")
        url = f"/api/v2/console/evenements/{self.ev.pk}/invitations/import/"
        r = self.console.post(url, {"fichier": SimpleUploadedFile("invites.csv", contenu.encode("utf-8-sig"))},
                              format="multipart").json()
        self.assertEqual((r["valides"], r["nb_invalides"], r["doublons"], r["deja_membres"]), (2, 1, 1, 1))
        self.assertFalse(InviteExterne.objects.exists())  # aperçu seulement
        r = self.console.post(url, {"fichier": SimpleUploadedFile("invites.csv", contenu.encode()), "confirmer": "1"},
                              format="multipart")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(InviteExterne.objects.count(), 2)
        from openpyxl import Workbook
        wb = Workbook()
        wb.active.append(["first name", "last name", "email", "organization"])
        wb.active.append(["Ama", "Bi", "ama@exemple.org", "ONG"])
        flux = io.BytesIO()
        wb.save(flux)
        r = self.console.post(url, {"fichier": SimpleUploadedFile("invites.xlsx", flux.getvalue()), "confirmer": "1"},
                              format="multipart").json()
        self.assertEqual(r["importes"], 1)
        self.assertEqual(InviteExterne.objects.get(email="ama@exemple.org").organisation, "ONG")

    def test_kpis_liste_export_relance(self):
        x = InviteExterne.objects.create(email="paul@exemple.org", prenom="Paul")
        c = self.campagne([{"type": "groupe", "id": self.groupe.pk}, {"type": "externe", "id": x.pk}])
        with mock.patch("invitations.envoi.pousser", return_value={}):
            self.valider_et_envoyer(c)
        services.repondre(Invitation.objects.get(fidele=self.m1).pk, self.m1.user, S.ACCEPTEE)
        d = self.console.get(f"/api/v2/console/evenements/{self.ev.pk}/invitations/").json()
        k = d["kpis"]
        self.assertEqual((k["invites"], k["acceptes"], k["sans_reponse"], k["taux_mobilisation"]), (3, 1, 2, 33.3))
        self.assertEqual((k["membres"]["invites"], k["externes"]["invites"], k["envois"]["email"]["envoyes"]), (2, 1, 1))
        liste = self.console.get(f"/api/v2/console/evenements/{self.ev.pk}/invitations/liste/?type=externe").json()
        self.assertEqual(liste["results"][0]["email"], "paul@exemple.org")
        csv = self.console.get(f"/api/v2/console/evenements/{self.ev.pk}/invitations/liste/?export=csv")
        self.assertIn(b"paul@exemple.org", b"".join(csv.streaming_content) if csv.streaming else csv.content)
        with mock.patch("invitations.services.declencher"):
            r = self.console.post(f"/api/v2/console/evenements/{self.ev.pk}/invitations/relancer/",
                                  {"statuts": ["en_attente"]}, format="json").json()
            self.assertEqual(r["relances"], 2)
            again = self.console.post(f"/api/v2/console/evenements/{self.ev.pk}/invitations/relancer/",
                                      {"statuts": ["en_attente"]}, format="json").json()
        self.assertEqual(again["relances"], 0)  # une relance manuelle par 12 h
        stats = self.console.get(f"/api/v2/console/evenements/{self.ev.pk}/invitations/statistiques/").json()
        self.assertEqual({l["libelle"] for l in stats["type"]}, {"Membres", "Invités externes"})
        self.assertEqual(stats["groupe"][0]["invites"], 2)
        hist = self.console.get(f"/api/v2/console/evenements/{self.ev.pk}/invitations/historique/").json()
        self.assertTrue(any(j["action"].startswith("Relance manuelle") for j in hist["journal"]))


class AgendaEtSpirituelTests(Base):
    def test_agenda_sur_invitation_et_autre_assemblee(self):
        c = self.campagne([{"type": "individu", "id": self.m1.pk}], acces="invitation")
        with mock.patch("invitations.envoi.pousser", return_value={}):
            self.valider_et_envoyer(c, self.national)
        c2 = CampagneInvitation.objects.create(evenement=evenement(self.a, titre="Ouvert"))
        services.enregistrer_cibles(c2, [("individu", self.m3.pk, "yao")])
        with mock.patch("invitations.envoi.pousser", return_value={}):
            self.valider_et_envoyer(c2, self.national)

        def titres(f):
            api = APIClient()
            api.force_authenticate(f.user)
            return {e["titre"] for e in api.get("/api/events/upcoming/?days=30").json()["results"]}
        self.assertIn("Convention de la moisson", titres(self.m1))
        self.assertNotIn("Convention de la moisson", titres(self.m2))  # sur invitation, non invité
        self.assertIn("Ouvert", titres(self.m3))  # invité d'une autre assemblée

    def test_versets_contextuels_et_ia_sans_citation(self):
        from fidele.models import BibleVerse, BibleVersion
        from vision.models import VersetReferentiel
        version, _ = BibleVersion.objects.get_or_create(code="LSG", defaults={"name": "Louis Segond", "language": "fr"})
        BibleVerse.objects.update_or_create(version=version, book_code="JHN", chapter=4, verse=35,
                                            defaults={"text": "Levez les yeux, et regardez les champs."})
        VersetReferentiel.objects.create(cle="JHN.4.35", livre="JHN", chapitre=4, verset=35, themes=["mission"],
                                         statut="valide")
        Evenement.objects.filter(pk=self.ev.pk).update(titre="Croisade d'évangélisation")
        self.ev.refresh_from_db()
        props = spirituel.proposer_versets(self.ev)
        self.assertEqual(props[0]["reference"], "Jean 4:35")
        self.assertEqual(props[0]["source"], "categorie")
        versets, err = spirituel.valider_versets(["Jean 4:35", "Jean 99:1"])
        self.assertEqual((len(versets), len(err)), (1, 1))
        c = self.campagne([], versets=versets)
        with mock.patch("ia.client.appeler"), mock.patch("ia.client.texte", return_value="Comme dit Jean 3:16, venez."):
            self.assertIsNone(spirituel.proposer_exhortation(c, self.resp))
        with mock.patch("ia.client.appeler"), mock.patch("ia.client.texte", return_value="Venez nombreux, le Seigneur "
                                                                                          "vous attend."):
            self.assertTrue(spirituel.proposer_exhortation(c, self.resp).startswith("Venez"))
        self.assertEqual(spirituel.rendre("{prenom} · {inconnu} · {evenement}", spirituel.valeurs(c, self.m1)),
                         "awa · {inconnu} · Croisade d'évangélisation")

    def test_mise_en_forme_du_message_conservee(self):
        """Paragraphes, listes et emojis de l'auteur arrivent tels quels : application, page web, e-mail, aperçu."""
        texte = ("🎄 NOËL DE GLOIRE  DES TOUT-PETITS\r\n\r\n\r\n\r\nBonjour {prenom} ,  bienvenue à {evenement} !\r\n \r\n"
                 "Au programme :\r\n🎁 Cadeaux <3\r\n🎭 Spectacles")
        x = InviteExterne.objects.create(email="paul@exemple.org", prenom="Paul", nom="Kra")
        c = self.campagne([{"type": "externe", "id": x.pk}, {"type": "individu", "id": self.m1.pk}])
        c.titre, c.message = "Invitation\n· {evenement}", texte
        c.save()
        mail.outbox.clear()
        with mock.patch("invitations.envoi.pousser", return_value={}):
            self.valider_et_envoyer(c)

        def attendu(prenom):
            return (f"🎄 NOËL DE GLOIRE DES TOUT-PETITS\n\nBonjour {prenom}, bienvenue à {self.ev.titre} !\n\n"
                    "Au programme :\n🎁 Cadeaux <3\n🎭 Spectacles")
        # Application et page web de l'invitation
        inv = Invitation.objects.get(fidele=self.m1)
        api = APIClient()
        api.force_authenticate(self.m1.user)
        self.assertEqual(api.get(f"/api/v2/invitations/{inv.pk}/").json()["message"], attendu("awa"))
        jeton = liens.jeton(Invitation.objects.get(externe=x))
        self.assertEqual(APIClient().get(f"/api/v2/invitations/publique/{jeton}/").json()["message"], attendu("Paul"))
        # E-mail : un paragraphe par bloc, un <br> par retour à la ligne, texte échappé ; version texte aérée
        self.assertEqual(len(mail.outbox), 1)
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn("🎄 NOËL DE GLOIRE DES TOUT-PETITS</p>", html)
        self.assertIn("Au programme :<br>🎁 Cadeaux &lt;3<br>🎭 Spectacles</p>", html)
        self.assertIn(attendu("Paul"), mail.outbox[0].body)
        # Le titre reste sur une ligne
        self.assertEqual(spirituel.titre_notification(c), f"Invitation · {self.ev.titre}")
        # Console : valeurs réelles pour l'aperçu
        api.force_authenticate(self.national)
        valeurs = api.get(f"/api/v2/console/evenements/{self.ev.pk}/invitations/").json()["valeurs"]
        self.assertEqual((valeurs["evenement"], valeurs["lieu"]), (self.ev.titre, self.ev.lieu))
        self.assertEqual(set(valeurs), {"evenement", "date", "heure", "lieu", "assemblee"})
