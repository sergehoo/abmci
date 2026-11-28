"""Lot 09, vague 1 — socle IA, assistant spirituel (INN-05), copilote administratif (INN-30).

Aucun appel réel à l'API : le client Anthropic est remplacé par un double qui vérifie aussi les paramètres
(modèle, repli serveur, outils stricts, absence de données personnelles)."""
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from emploi.tests import BaseModules
from fidele.models import BibleVerse, BibleVersion
from rbac.models import AccessRole

from . import client as ia_client
from .models import Conversation, Message, Utilisation

CLE = "sk-ant-test-factice"


def texte(t):
    return SimpleNamespace(type="text", text=t)


def outil(id_, nom, entree):
    return SimpleNamespace(type="tool_use", id=id_, name=nom, input=entree)


def reponse(*blocs, stop="end_turn"):
    return SimpleNamespace(content=list(blocs), stop_reason=stop, model="claude-opus-5-5",
                           usage=SimpleNamespace(input_tokens=1500, output_tokens=200, cache_read_input_tokens=1200,
                                                 cache_creation_input_tokens=0))


class FauxClient:
    def __init__(self, *reponses):
        self.reponses, self.appels = list(reponses), []
        self.messages = SimpleNamespace(create=self.create, stream=self.stream)

    def stream(self, **params):
        reponse = self.create(**params)
        self.appels[-1]["flux"] = True

        class Flux:
            def __enter__(self_):
                return SimpleNamespace(get_final_message=lambda: reponse)

            def __exit__(self_, *exc):
                return False
        return Flux()

    def create(self, **params):
        import copy
        self.appels.append(copy.deepcopy({k: v for k, v in params.items() if k != "messages"}) | {"messages": list(params["messages"])})
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@override_settings(ANTHROPIC_API_KEY=CLE, IA_QUOTAS={"assistant": 30, "copilote": 60})
class AssistantTests(BaseModules):
    flags = ("ia", "portail")

    def setUp(self):
        super().setUp()
        lsg = BibleVersion.objects.get_or_create(code="LSG", defaults={"name": "Louis Segond 1910"})[0]  # créée par bible 0003
        BibleVerse.objects.create(version=lsg, book="Jean", chapter=3, verse=16,
                                  text="Car Dieu a tant aimé le monde qu'il a donné son Fils unique, afin que quiconque "
                                       "croit en lui ne périsse point, mais qu'il ait la vie éternelle.")
        self.u = self.membre()
        self.u.first_name = "Mariam"
        self.u.save()

    def poser(self, faux, question, user=None, **extra):
        with mock.patch("ia.client.client", return_value=faux):
            return self.jwt(user or self.u).post(reverse("ia:question"), {"question": question, **extra}, format="json")

    def test_reponse_fondee_sur_la_bible_en_base(self):
        faux = FauxClient(
            reponse(outil("t1", "rechercher_bible", {"mots_cles": "tant aimé monde", "livre": None}), stop="tool_use"),
            reponse(texte("Dieu vous aime : « Car Dieu a tant aimé le monde… » (Jean 3:16).")))
        r = self.poser(faux, "Est-ce que Dieu m'aime vraiment ?")
        self.assertEqual(r.status_code, 201, r.content)
        m = r.json()["message"]
        self.assertEqual(m["citations"][0]["reference"], "Jean 3:16")
        self.assertTrue(m["citations"][0]["texte"].startswith("Car Dieu a tant aimé le monde"))
        self.assertIn("ne remplace pas", r.json()["mention"])
        premier, second = faux.appels
        self.assertEqual(premier["model"], "claude-opus-5-5")
        self.assertFalse({"fallbacks", "betas"} & set(premier))  # aucun repli vers un autre modèle
        self.assertNotIn("thinking", premier)  # raisonnement adaptatif par défaut sur ce modèle
        self.assertEqual(premier["output_config"], {"effort": "medium"})
        self.assertTrue(all(o["strict"] for o in premier["tools"]))
        resultat = second["messages"][-1]["content"][0]
        self.assertEqual(resultat["tool_use_id"], "t1")
        self.assertIn("Jean 3:16 — Car Dieu a tant aimé", resultat["content"])
        self.assertNotIn("Mariam", str(faux.appels))  # le nom du membre n'est jamais transmis
        self.assertEqual(Utilisation.objects.filter(fonction="assistant").count(), 2)
        self.assertEqual(Utilisation.objects.first().tokens_cache_lus, 1200)
        # Suite de la conversation : l'historique est renvoyé
        faux2 = FauxClient(reponse(texte("Oui, et il vous invite à lui répondre par la foi.")))
        r2 = self.poser(faux2, "Et ensuite ?", conversation=r.json()["conversation"])
        self.assertEqual(r2.status_code, 201)
        self.assertEqual([x["role"] for x in faux2.appels[0]["messages"]], ["user", "assistant", "user"])

    def test_detresse_urgences_et_orientation(self):
        faux = FauxClient(reponse(texte("Vous n'êtes pas seul(e). Parlez-en tout de suite à quelqu'un de confiance.")))
        m = self.poser(faux, "Je n'en peux plus, je veux en finir avec la vie").json()["message"]
        self.assertTrue(m["urgence"] and m["orientation"])
        self.assertIn("SAMU : 185", m["texte"])

    def test_orientation_par_l_outil_et_refus(self):
        faux = FauxClient(reponse(outil("t1", "orienter_vers_pasteur", {"motif": "choix de mariage"}), stop="tool_use"),
                          reponse(texte("Parlez-en à votre pasteur.")))
        self.assertTrue(self.poser(faux, "Dois-je épouser Paul ?").json()["message"]["orientation"])
        refus = self.poser(FauxClient(reponse(stop="refusal")), "…").json()["message"]
        self.assertIn("ne peux pas répondre", refus["texte"])
        self.assertTrue(Utilisation.objects.filter(statut="refus").exists())

    def test_confidentialite_quota_et_indisponibilite(self):
        r = self.poser(FauxClient(reponse(texte("Amen."))), "Bonjour")
        cid = r.json()["conversation"]
        self.assertEqual(self.jwt(self.membre()).get(reverse("ia:conversation", args=[cid])).status_code, 404)
        self.assertEqual(len(self.jwt(self.u).get(reverse("ia:conversation", args=[cid])).json()["messages"]), 2)
        with override_settings(IA_QUOTAS={"assistant": 1}):
            self.assertEqual(self.poser(FauxClient(), "Encore ?").status_code, 429)
        erreur = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
        r = self.poser(FauxClient(erreur), "Bonsoir")
        self.assertEqual(r.status_code, 503)
        self.assertTrue(Utilisation.objects.filter(statut="erreur").exists())
        with override_settings(ANTHROPIC_API_KEY=""):
            self.assertEqual(self.poser(FauxClient(), "Bonjour").status_code, 503)
        self.assertTrue(self.jwt(self.u).get(reverse("ia:conversations")).json()["configure"])
        # Suppression et purge
        Conversation.objects.filter(pk=cid).update(updated_at=timezone.now() - timedelta(days=120))
        from ia.api import purger
        self.assertEqual(purger(), 1)
        self.assertFalse(Message.objects.exists())

    def test_flag_ferme(self):
        from rbac.models import FeatureFlag
        FeatureFlag.objects.filter(code="ia").update(enabled=False)
        self.assertEqual(self.poser(FauxClient(), "Bonjour").status_code, 404)


@override_settings(ANTHROPIC_API_KEY=CLE, IA_QUOTAS={"assistant": 30, "copilote": 60})
class CopiloteTests(BaseModules):
    flags = ("portail",)

    def setUp(self):
        super().setUp()
        role = AccessRole.objects.create(code="ia-locale", name="IA locale", permissions=[
            "ia.view", "dashboard.view", "rapports.view", "evenements.view", "solidarite.view"])
        self.resp = self.membre(role=role)

    def demander(self, faux, question, user=None):
        with mock.patch("ia.client.client", return_value=faux):
            return self.session(user or self.resp).post(reverse("console:ia-copilote"), {"question": question}, format="json")

    def test_outils_dans_le_perimetre_et_sans_donnees_nominatives(self):
        from solidarite.models import DemandeAide
        DemandeAide.objects.create(beneficiaire=self.membre().fidele, eglise=self.cocody, type="scolaire", situation="…")
        DemandeAide.objects.create(beneficiaire=self.membre(eglise="yop").fidele, eglise=self.yop, type="scolaire", situation="…")
        faux = FauxClient(
            reponse(outil("a", "elements_a_traiter", {}), outil("b", "rapport_assemblees", {"debut": "2026-11-01", "fin": "2026-11-27"}),
                    stop="tool_use"),
            reponse(texte("## Synthèse\n- 1 demande d'aide à instruire à ABMCI Cocody.")))
        r = self.demander(faux, "Qu'est-ce qui m'attend cette semaine ?")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["outils"], ["elements_a_traiter", "rapport_assemblees"])
        resultats = {x["tool_use_id"]: x["content"] for x in faux.appels[1]["messages"][-1]["content"]}
        self.assertIn('"demandes_aide_deposees": 1', resultats["a"])  # assemblée de Cocody seulement
        self.assertIn("ABMCI Cocody", resultats["b"])
        self.assertNotIn("ABMCI Yopougon", resultats["b"])
        self.assertNotIn("Prenom", str(faux.appels))  # aucune donnée nominative
        self.assertIn("Date du jour", faux.appels[0]["messages"][-1]["content"])

    def test_droits_et_consommation(self):
        self.assertEqual(self.demander(FauxClient(), "x", user=self.membre(role="secretaire")).status_code, 403)
        faux = FauxClient(reponse(outil("a", "tableau_de_bord", {"periode_jours": 30}), stop="tool_use"),
                          reponse(texte("Voici le tableau de bord.")))
        self.assertEqual(self.demander(faux, "Tableau de bord du mois ?").status_code, 200)
        self.assertEqual(self.session(self.resp).get(reverse("console:ia-consommation")).status_code, 403)
        gestion = AccessRole.objects.create(code="ia-gestion", name="IA gestion", portee="national", permissions=["ia.view", "ia.manage"])
        admin = self.membre(role=gestion, national=True)
        c = self.session(admin).get(reverse("console:ia-consommation")).json()
        self.assertEqual((c["appels"], c["par_fonction"][0]["fonction"]), (2, "copilote"))
        self.assertGreater(c["cout_estime_usd"], 0)


@override_settings(ANTHROPIC_API_KEY=CLE, IA_QUOTAS={"assistant": 30, "copilote": 60}, IA_BUDGET_MENSUEL_USD=50)
class ConfigurationIATests(BaseModules):
    """Lot 10 : activation, modèle, effort et quota par fonction, plafond mensuel, numéros d'urgence, citations."""
    flags = ("ia", "portail")

    def setUp(self):
        super().setUp()
        lsg = BibleVersion.objects.get_or_create(code="LSG", defaults={"name": "Louis Segond 1910"})[0]  # créée par bible 0003
        BibleVerse.objects.create(version=lsg, book="Jean", chapter=3, verse=16, text="Car Dieu a tant aimé le monde…")
        BibleVerse.objects.create(version=lsg, book="Ésaïe", chapter=53, verse=5, text="Mais il était blessé pour nos péchés…")
        self.u = self.membre()
        gestion = AccessRole.objects.create(code="ia-nat", name="IA nationale", portee="national", permissions=["ia.view", "ia.manage"])
        self.admin = self.membre(role=gestion, national=True)

    def regler(self, donnees, user=None):
        return self.session(user or self.admin).patch(reverse("console:ia-configuration"), donnees, format="json")

    def poser(self, faux, question="Bonjour"):
        with mock.patch("ia.client.client", return_value=faux):
            return self.jwt(self.u).post(reverse("ia:question"), {"question": question}, format="json")

    def test_reglages_par_fonction(self):
        self.assertEqual(self.regler({"fonctions": {"assistant": {"active": True}}}, user=self.membre(role="admin_local")).status_code, 403)
        self.assertEqual(self.regler({"fonctions": {"inconnue": {"active": True}}}).status_code, 400)
        self.assertEqual(self.regler({"fonctions": {"assistant": {"active": True, "effort": "extreme"}}}).status_code, 400)
        r = self.regler({"fonctions": {"assistant": {"active": True, "modele": "claude-sonnet-5-5", "effort": "low", "quota": 2}}})
        self.assertEqual(r.status_code, 200, r.content)
        ligne = next(f for f in r.json()["fonctions"] if f["code"] == "assistant")
        self.assertEqual((ligne["modele_effectif"], ligne["effort"], ligne["quota"]), ("claude-sonnet-5-5", "low", 2))
        faux = FauxClient(reponse(texte("Amen.")))
        self.assertEqual(self.poser(faux).status_code, 201)
        self.assertEqual((faux.appels[0]["model"], faux.appels[0]["output_config"]), ("claude-sonnet-5-5", {"effort": "low"}))
        self.assertEqual(self.jwt(self.u).get(reverse("ia:conversations")).json()["quota_restant"], 1)
        # Désactivation : aucune requête envoyée
        self.regler({"fonctions": {"assistant": {"active": False}}})
        r = self.poser(FauxClient())
        self.assertEqual(r.status_code, 503)
        self.assertIn("désactivée", r.json()["detail"])
        self.assertFalse(self.jwt(self.u).get(reverse("ia:conversations")).json()["active"])

    def test_plafond_mensuel(self):
        Utilisation.objects.create(fonction="copilote", modele="claude-opus-5-5", tokens_sortie=3_000_000)  # 60 USD
        r = self.poser(FauxClient())
        self.assertEqual(r.status_code, 503)
        self.assertIn("budget mensuel", r.json()["detail"])
        self.assertTrue(self.session(self.admin).get(reverse("console:ia-configuration")).json()["budget"]["atteint"])
        self.regler({"budget_mensuel_usd": "100.00"})
        self.assertEqual(self.poser(FauxClient(reponse(texte("Amen.")))).status_code, 201)
        # Un modèle sans tarif connu est compté au tarif le plus élevé
        self.assertEqual(ia_client.tarif("modele-inconnu")["sortie"], 20.0)
        self.assertEqual(ia_client.tarif("anthropic.claude-sonnet-5-5")["sortie"], 10.0)

    def test_urgences_configurables_et_citations_verifiees(self):
        self.assertEqual(self.regler({"numeros_urgence": "aucun"}).status_code, 400)
        self.regler({"numeros_urgence": "SAMU : 185 · Pompiers : 180 · Police : 170 · Écoute : 143"})
        m = self.poser(FauxClient(reponse(texte("Vous comptez pour Dieu."))), "Je veux me tuer").json()["message"]
        self.assertIn("Écoute : 143", m["texte"])
        faux = FauxClient(reponse(texte("Voyez Jean 3:16, Esaïe 53:5 et Romains 99:1.")))
        m = self.poser(faux, "Que dit la Bible du salut ?").json()["message"]
        self.assertIn("À vérifier : Romains 99:1 n'a pas été trouvé", m["texte"])
        self.assertNotIn("Jean 3:16 n'a", m["texte"])

    def test_fournisseurs(self):
        with override_settings(IA_FOURNISSEUR="bedrock", ANTHROPIC_API_KEY=""):
            self.assertTrue(ia_client.configuree())
        with override_settings(IA_FOURNISSEUR="inconnu"):
            self.assertFalse(ia_client.configuree())
        self.assertEqual(self.session(self.admin).get(reverse("console:ia-configuration")).json()["fournisseur"], "anthropic")
