"""Campagnes massives simulées (1 000, 5 000, 10 000 invités) : aucun envoi réel (FCM simulé, e-mails en mémoire).

    INVITATIONS_CHARGE=1 python manage.py test invitations.tests_charge

Mesure la validation (résolution, déduplication, création), l'envoi par lots (Celery : `traiter` par 1 000, FCM par
500), la nouvelle tentative après panne, l'annulation en cours d'envoi et la fréquence maximale de rappels.
"""
import os
import time
from unittest import skipUnless
from datetime import time as heure
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings, tag
from django.utils import timezone

from abmci.factories import ensure_reference_data, make_eglise, make_user
from fidele.models import Device, Fidele
from rbac.models import AccessRole, RoleAssignment

from . import ciblage, envoi, services
from .models import CampagneInvitation, CibleInvitation, EnvoiInvitation, Invitation, ParametresMobilisation
from .tests import evenement

MESURES = []


def creer_membres(n, eglise):
    """n membres (sans hachage de mot de passe), un sur trois avec un appareil (versions mélangées)."""
    ensure_reference_data()
    User = get_user_model()
    debut = User.objects.count()
    User.objects.bulk_create([User(username=f"charge{debut + i}", email=f"charge{debut + i}@exemple.test",
                                   first_name=f"Membre{i}", password="!") for i in range(n)], batch_size=2000)
    users = list(User.objects.filter(username__in=[f"charge{debut + i}" for i in range(n)]))
    existants = set(Fidele.objects.filter(user__in=users).values_list("user_id", flat=True))
    Fidele.objects.bulk_create([Fidele(user=u, eglise=eglise, qlook_id=f"QLC{u.pk}AB") for u in users
                                if u.pk not in existants], batch_size=2000)
    Fidele.objects.filter(user__in=users).update(eglise=eglise)
    Device.objects.bulk_create([Device(user=u, token=f"jeton-{u.pk}", platform="android",
                                       app_version="1.14.0+32" if i % 2 else "") for i, u in enumerate(users) if i % 3 == 0],
                               batch_size=2000)
    return users


def faux_fcm():
    """send_each simulé : chaque message réussit ; compte les appels (lots)."""
    appels = []

    def send_each(messages, dry_run=False):
        appels.append(len(messages))
        return SimpleNamespace(responses=[SimpleNamespace(success=True, exception=None) for _ in messages],
                               success_count=len(messages))
    return appels, send_each


@tag("charge")
@skipUnless(os.environ.get("INVITATIONS_CHARGE"), "Simulation de charge : lancer avec INVITATIONS_CHARGE=1")
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class CampagneMassiveTests(TestCase):
    def setUp(self):
        p = ParametresMobilisation.courant()
        p.silence_debut = p.silence_fin = heure(0, 0)
        p.save()
        self.eglise = make_eglise("Grande assemblée")
        self.resp = make_user("resp-charge", staff=True)
        r = AccessRole.objects.create(code="resp-charge", name="R", portee="national",
                                      permissions=["evenements.view", "evenements.update"])
        RoleAssignment.objects.create(user=self.resp, role=r)
        from rbac.services import resolve_grants
        self.grants = resolve_grants(self.resp)

    def campagne(self):
        ev = evenement(self.eglise, debut_dans=timedelta(days=10))
        c = CampagneInvitation.objects.create(evenement=ev, titre="Invitation · {evenement}",
                                              message="Bien-aimé(e) {prenom}, venez.")
        CibleInvitation.objects.create(campagne=c, type="communaute", libelle="Toute la communauté")
        CibleInvitation.objects.create(campagne=c, type="assemblee", objet_id=self.eglise.pk, libelle="Doublon")
        return c

    def envoyer_tout(self, maintenant=None):
        total = {"envoyes": 0, "ignores": 0, "reportes": 0, "echecs": 0}
        while True:
            b = envoi.traiter(maintenant=maintenant)
            for k, v in b.items():
                total[k] += v
            if sum(b.values()) == 0:
                return total

    def test_1000_5000_10000_invites(self):
        for n, a_creer in ((1000, 1000), (5000, 4000), (10000, 5000)):  # membres ajoutés à chaque palier
            Invitation.objects.all().delete()
            CampagneInvitation.objects.all().delete()
            self.mesurer_palier(n, a_creer)
        print("\n" + "\n".join(MESURES))

    def mesurer_palier(self, n, a_creer):
        creer_membres(a_creer, self.eglise)
        c = self.campagne()
        appels, send_each = faux_fcm()
        with mock.patch("abmci.notifications.fcm.is_configured", return_value=True), \
                mock.patch("abmci.notifications.fcm._ensure_initialized"), \
                mock.patch("firebase_admin.messaging.send_each", side_effect=send_each), \
                mock.patch("invitations.services.declencher"), self.captureOnCommitCallbacks(execute=True):
            t0 = time.perf_counter()
            nouvelles = services.valider(c, self.resp, self.grants)
            t1 = time.perf_counter()
            bilan = self.envoyer_tout()
            t2 = time.perf_counter()
            self.assertEqual(services.valider(c, self.resp, self.grants), 0)  # déduplication
            self.assertEqual(self.envoyer_tout()["envoyes"], 0)  # idempotence
        invites = ciblage.eligibles().count()  # toute la communauté (responsable du test compris)
        self.assertEqual((nouvelles, bilan["envoyes"]), (invites, invites))
        self.assertTrue(appels and all(a <= 500 for a in appels))
        MESURES.append(f"{invites:>6} invités : validation {t1 - t0:5.1f} s, envoi {t2 - t1:6.1f} s "
                       f"({invites / max(t2 - t1, 1e-6):6.0f} envois/s), {len(appels)} lot(s) FCM, {sum(appels)} message(s)")

    def test_panne_fcm_annulation_et_frequence(self):
        creer_membres(1500, self.eglise)
        c = self.campagne()
        appels, send_each = faux_fcm()
        pannes = {"n": 1}

        def instable(messages, dry_run=False):
            if pannes["n"]:
                pannes["n"] -= 1
                raise ConnectionError("FCM indisponible")
            return send_each(messages)
        with mock.patch("abmci.notifications.fcm.is_configured", return_value=True), \
                mock.patch("abmci.notifications.fcm._ensure_initialized"), \
                mock.patch("firebase_admin.messaging.send_each", side_effect=instable), \
                mock.patch("invitations.services.declencher"), self.captureOnCommitCallbacks(execute=True):
            services.valider(c, self.resp, self.grants)
            premier = envoi.traiter()  # 1er lot de 1 000 ; le 1er appel FCM échoue (500 messages)
            self.assertGreater(premier["reportes"], 0)  # nouvelle tentative programmée (pas d'échec définitif)
            retente = self.envoyer_tout(maintenant=timezone.now() + timedelta(minutes=6))
            total = ciblage.eligibles().count()
            self.assertEqual(EnvoiInvitation.objects.filter(invitation__campagne=c, type="invitation",
                                                            statut="envoye").count(), total)
            self.assertEqual(EnvoiInvitation.objects.filter(statut="echec").count(), 0)
            self.assertGreater(retente["envoyes"], 0)
            # Annulation en cours de campagne : invitations annulées, prévenus seulement ceux déjà notifiés
            c2 = self.campagne()
            services.valider(c2, self.resp, self.grants)
            envoi.traiter()  # 1 000 notifiés sur 1 500
            prevenus = services.annuler_campagne(c2)
            self.assertEqual(prevenus, 1000)
            self.envoyer_tout()
            self.assertEqual(Invitation.objects.filter(campagne=c2, envoyee_le__isnull=True).count(), total - 1000)
            self.assertFalse(EnvoiInvitation.objects.filter(invitation__campagne=c2, statut="prevu").exists())
            self.assertEqual(EnvoiInvitation.objects.filter(invitation__campagne=c2, type="annulation",
                                                            statut="envoye").count(), 1000)
            # Fréquence maximale : 5 rappels échus le même jour pour chaque invité → 3 au plus envoyés
            invs = list(Invitation.objects.filter(campagne=c)[:200])
            maintenant = timezone.now()
            for inv in invs:
                Invitation.objects.filter(pk=inv.pk).update(statut="acceptee")
                for k in range(5):
                    services.planifier(inv, EnvoiInvitation.Type.RELANCE_MANUELLE, f"manuelle:charge{k}", maintenant,
                                       details={})
            Invitation.objects.filter(pk__in=[i.pk for i in invs]).update(statut="en_attente")
            self.envoyer_tout()
            par_invite = EnvoiInvitation.objects.filter(invitation__in=invs, type="manuelle", statut="envoye").count()
            self.assertLessEqual(par_invite, 3 * len(invs))
