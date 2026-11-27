"""Lot 08, vague 2 — Mentorat et discipulat (INN-25) : mentors validés, demandes, affectation avec parcours,
objectifs, notes privées / partagées, rencontres = rendez-vous pastoraux."""
from datetime import timedelta
from unittest import mock

from django.urls import reverse
from django.utils import timezone

from emploi.tests import PUSH, BaseModules
from pastorale.models import RendezVous
from rbac.models import AccessRole

from .models import Accompagnement, ModeleParcours


class MentoratTests(BaseModules):
    flags = ("mentorat", "portail")

    def setUp(self):
        super().setUp()
        self.pasteur = self.membre(role="pasteur")
        self.mentor_user = self.membre()
        r = self.jwt(self.mentor_user).put(reverse("mentorat:candidature"), {"domaines": ["bapteme", "discipulat"], "capacite": 1,
                                                                             "presentation": "Diacre depuis 10 ans"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.mentor_id = r.json()["id"]

    def valider_mentor(self):
        r = self.session(self.pasteur).post(reverse("console:mentorat-mentor", args=[self.mentor_id]), {"action": "valider"}, format="json")
        self.assertEqual(r.json()["statut"], "valide")

    def demande(self, user=None, **extra):
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.jwt(user or self.membre(eglise=None)).post(reverse("mentorat:demandes"), {
                "type": "bapteme", "message": "Je souhaite me faire baptiser.", "eglise": self.cocody.pk, **extra}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json(), push

    def affecter(self, demande_id, modele=None):
        with mock.patch(PUSH, return_value=(1, 0)) as push, self.captureOnCommitCallbacks(execute=True):
            r = self.session(self.pasteur).post(reverse("console:mentorat-demande", args=[demande_id]),
                                                {"action": "affecter", "mentor": self.mentor_id, "modele": modele}, format="json")
        return r, push

    def test_candidature_reservee_aux_fideles_et_validation(self):
        self.assertEqual(self.jwt(self.membre(eglise=None)).put(reverse("mentorat:candidature"), {"domaines": ["jeunes"]},
                                                                  format="json").status_code, 403)
        self.assertEqual(self.jwt(self.membre()).get(reverse("mentorat:mentors")).json(), [])  # candidat : pas encore listé
        autre_pasteur = self.membre(eglise="yop", role="pasteur")
        self.assertEqual(self.session(autre_pasteur).post(reverse("console:mentorat-mentor", args=[self.mentor_id]),
                                                          {"action": "valider"}, format="json").status_code, 404)
        self.valider_mentor()
        mentors = self.jwt(self.membre()).get(reverse("mentorat:mentors")).json()
        self.assertEqual((len(mentors), sorted(mentors[0])), (1, ["domaines", "eglise", "id", "nom", "presentation"]))

    def test_parcours_bapteme_complet(self):
        self.valider_mentor()
        modele = ModeleParcours.objects.get(type="bapteme")
        self.assertFalse(modele.actif)  # modèle proposé, à relire et activer
        self.assertEqual(self.session(self.pasteur).patch(reverse("console:mentorat-modele", args=[modele.pk]), {"actif": True},
                                                          format="json").status_code, 403)  # modèle national
        role = AccessRole.objects.create(code="pastorale-nationale", name="Pastorale nationale", portee="national",
                                         permissions=[f"pastorale.{a}" for a in ("view", "update", "manage")])
        national = self.membre(role=role, national=True)
        self.session(national).patch(reverse("console:mentorat-modele", args=[modele.pk]), {"actif": True}, format="json")
        mentore = self.membre(eglise=None)  # non-fidèle accompagné par l'assemblée choisie
        d, push = self.demande(mentore)
        self.assertIn(self.pasteur.pk, push.call_args.args[0])
        self.assertNotIn("baptiser", str(push.call_args))  # message confidentiel jamais notifié
        self.assertEqual(self.jwt(mentore).post(reverse("mentorat:demandes"), {"type": "discipulat", "eglise": self.cocody.pk},
                                                format="json").status_code, 409)
        r, push = self.affecter(d["id"], modele.pk)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual({tuple(c.args[0]) for c in push.call_args_list}, {(mentore.pk,), (self.mentor_user.pk,)})
        a = Accompagnement.objects.get()
        self.assertEqual(a.objectifs.count(), 6)
        # Capacité du mentor atteinte
        d2, _ = self.demande(self.membre(eglise=None))
        self.assertEqual(self.affecter(d2["id"])[0].status_code, 400)
        m = self.jwt(self.mentor_user)
        url = reverse("mentorat:accompagnement", args=[a.pk])
        m.post(reverse("mentorat:notes", args=[a.pk]), {"texte": "Fragile sur l'assurance du salut", "partagee": False}, format="json")
        m.post(reverse("mentorat:notes", args=[a.pk]), {"texte": "Lire Romains 6 pour jeudi", "partagee": True}, format="json")
        objectif = a.objectifs.first()
        r = m.patch(reverse("mentorat:objectif", args=[a.pk, objectif.pk]), {"atteint": True}, format="json").json()
        self.assertEqual(r["progression"], 17)
        debut = timezone.now() + timedelta(days=2)
        r = m.post(reverse("mentorat:rencontres", args=[a.pk]), {"debut": debut.isoformat(), "sujet": "Le sens du baptême", "mode": "visio",
                                                                 "lien_visio": "https://meet.example.org/abc"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        rdv = RendezVous.objects.get()
        self.assertEqual((rdv.demandeur, rdv.pasteur, rdv.statut, rdv.motif), (mentore, self.mentor_user, "confirme", "sacrement"))
        vue = self.jwt(mentore).get(url).json()
        self.assertEqual(([n["texte"] for n in vue["notes"]], vue["rencontres"][0]["sujet"]), (["Lire Romains 6 pour jeudi"], "Le sens du baptême"))
        self.assertEqual(self.jwt(mentore).post(reverse("mentorat:objectifs", args=[a.pk]), {"titre": "x"}, format="json").status_code, 403)
        self.assertEqual(self.jwt(self.membre()).get(url).status_code, 403)
        self.assertEqual(len(self.session(self.pasteur).get(reverse("console:mentorat-accompagnements")).json()), 1)
        moi = self.jwt(self.mentor_user).get(reverse("mentorat:moi")).json()
        self.assertEqual(len(moi["mentores"][0]["notes"]), 2)  # le mentor voit aussi ses notes privées
