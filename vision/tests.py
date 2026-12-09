"""Vision spirituelle et Parole du jour : calendrier chrétien (fêtes mobiles), priorités et conflits, anti-répétition,
changement d'année, secours sans référentiel ni IA, notifications dédupliquées, circuit de validation, API membres,
console, partage universel et compatibilité avec l'ancien verset du jour."""
from datetime import date, datetime, time, timedelta
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from abmci.factories import fidele_of, make_eglise, make_user
from bible.models import VersetDuJourProgramme
from fidele.models import BibleVerse, BibleVersion, VerseOfDay
from rbac.models import AccessRole, RoleAssignment

from . import calendrier, moteur, services
from .models import EnvoiParole, ParoleDuJour, PreferenceParole, TempsFort, ThemeSpirituel, VersetReferentiel


def versets(livre, chapitre, debut, fin=None, version="LSG"):
    v = BibleVersion.objects.filter(code=version).first() or BibleVersion.objects.create(
        code=version, name=version, language="fr", licence="domaine_public", publiee=True)
    for n in range(debut, (fin or debut) + 1):
        BibleVerse.objects.get_or_create(version=v, book_code=livre, chapter=chapitre, verse=n,
                                         defaults={"book": livre, "text": f"{livre} {chapitre}:{n} texte"})


def referentiel(livre, chapitre, verset, themes=(), circonstances=(), statut="valide", fin=None):
    versets(livre, chapitre, verset, fin)
    cle = f"{livre}.{chapitre}.{verset}" + (f"-{fin}" if fin else "")
    return VersetReferentiel.objects.create(cle=cle, livre=livre, chapitre=chapitre, verset=verset, verset_fin=fin,
                                            themes=list(themes), circonstances=list(circonstances), statut=statut)


def theme(annee, mois=None, **extra):
    debut = date(annee, mois or 1, 1)
    fin = (date(annee, mois + 1, 1) - timedelta(days=1)) if mois and mois < 12 else date(annee, 12, 31)
    valeurs = {"niveau": "mensuel" if mois else "annuel", "annee": annee, "mois": mois, "titre": f"Thème {annee}-{mois}",
               "debut": debut, "fin": fin, "references": ["Ésaïe 60:20-22"], "statut": "valide", **extra}
    return ThemeSpirituel.objects.create(**valeurs)


def role(user, *perms, eglise=None):
    r = AccessRole.objects.create(code=f"v-{user.username}", name="Test", portee="national" if not eglise else
                                  "assemblee", permissions=list(perms))
    RoleAssignment.objects.create(user=user, role=r, eglise=eglise)
    return user


class CalendrierTests(TestCase):
    def test_paques_et_fetes_mobiles(self):
        for annee, attendu in [(2024, date(2024, 3, 31)), (2025, date(2025, 4, 20)), (2026, date(2026, 4, 5)),
                               (2027, date(2027, 3, 28)), (2038, date(2038, 4, 25)), (2285, date(2285, 3, 22))]:
            self.assertEqual(calendrier.paques(annee), attendu)
        f = calendrier.fetes(2026)
        self.assertEqual(f[date(2026, 4, 3)], "vendredi_saint")
        self.assertEqual(f[date(2026, 5, 14)], "ascension")
        self.assertEqual(f[date(2026, 5, 24)], "pentecote")
        self.assertEqual(f[date(2026, 2, 18)], "cendres")
        self.assertEqual(calendrier.fete(date(2026, 12, 25)), "noel")

    def test_temps_liturgiques(self):
        self.assertEqual(calendrier.debut_avent(2026), date(2026, 11, 29))
        self.assertEqual(calendrier.debut_avent(2022), date(2022, 11, 27))  # Noël un dimanche
        self.assertEqual(calendrier.saison(date(2026, 12, 8)), "avent")
        self.assertEqual(calendrier.saison(date(2026, 3, 1)), "careme")
        self.assertEqual(calendrier.saison(date(2026, 3, 30)), "semaine_sainte")
        self.assertEqual(calendrier.saison(date(2026, 4, 20)), "temps_pascal")
        self.assertIsNone(calendrier.saison(date(2026, 7, 14)))


class MoteurTests(TestCase):
    def setUp(self):
        self.eglise = make_eglise("Cocody")
        self.autre = make_eglise("Yopougon")
        referentiel("JHN", 3, 16, themes=["amour"])
        referentiel("LUK", 2, 10, ["incarnation"], ["noel"], fin=11)
        referentiel("ISA", 58, 6, ["jeune"], ["jeune"])
        referentiel("PSA", 133, 1, ["unite"], ["convention"])
        referentiel("MAT", 5, 14, ["temoignage"], fin=16)
        referentiel("ACT", 4, 20, ["temoignage"])

    def test_priorite_programme_fete_temps_fort_theme_quotidien(self):
        noel = date(2026, 12, 25)
        theme(2026, themes=["temoignage"])
        TempsFort.objects.create(titre="Jeûne national", type="jeune", debut=noel, fin=noel)
        # Fête > temps fort > thème
        d = moteur.decider(noel)
        self.assertEqual((d["source"], d["circonstance"], d["cle"]), ("celebration", "noel", "LUK.2.10-11"))
        # Verset officiel programmé et validé > fête ; un brouillon est ignoré
        versets("ISA", 9, 5)
        VersetDuJourProgramme.objects.create(date=noel, livre="ISA", chapitre=9, verset=5, statut="brouillon")
        self.assertEqual(moteur.decider(noel)["source"], "celebration")
        VersetDuJourProgramme.objects.filter(date=noel).update(statut="valide", meditation="Méditation officielle")
        d = moteur.decider(noel)
        self.assertEqual((d["source"], d["cle"], d["meditation"]), ("programme", "ISA.9.5", "Méditation officielle"))
        self.assertEqual(d["contexte"], "Noël")
        # Temps fort > thème (jour ordinaire)
        jour = date(2026, 7, 14)
        TempsFort.objects.create(titre="Jeûne de juillet", type="jeune", debut=jour, fin=jour)
        d = moteur.decider(jour)
        self.assertEqual((d["source"], d["cle"], d["contexte"]), ("evenement", "ISA.58.6", "Jeûne de juillet"))
        # Thème du mois puis de l'année
        d = moteur.decider(date(2026, 7, 15))
        self.assertEqual(d["source"], "theme")
        self.assertIn(d["cle"], {"MAT.5.14-16", "ACT.4.20", "ISA.60.20-22"})
        self.assertIn("Thème de l’année", d["contexte"])

    def test_jour_de_lancement_donne_le_passage_du_theme(self):
        versets("ISA", 60, 20, 22)
        theme(2026, 9, titre="Témoins dans la cité", references=["Actes 4:20"], themes=["temoignage"])
        d = moteur.decider(date(2026, 9, 1))
        self.assertEqual((d["source"], d["cle"]), ("theme", "ACT.4.20"))
        self.assertEqual(d["contexte"], "Thème du mois · Témoins dans la cité")

    def test_vivier_du_theme_epuise_sans_repetition(self):
        theme(2026, 8, titre="Lumière", references=["Actes 4:20"], themes=[])
        jours = [date(2026, 8, 1) + timedelta(days=i) for i in range(4)]
        cles = [moteur.parole(j).cle for j in jours]
        self.assertEqual(cles[0], "ACT.4.20")  # jour de lancement : passage du thème
        self.assertEqual(len(set(cles)), 4)  # ensuite : sélection quotidienne, pas de répétition du thème
        self.assertEqual(ParoleDuJour.objects.get(date=jours[1]).source, "quotidien")

    def test_apercu_du_mois_sans_repetition(self):
        simules = {}
        prevus = [moteur.apercu(date(2026, 7, 1) + timedelta(days=i), simules=simules)["reference"] for i in range(6)]
        self.assertEqual(len(set(prevus)), 6)
        self.assertFalse(ParoleDuJour.objects.exists())

    def test_temps_forts_simultanes_et_local(self):
        jour = date(2026, 7, 14)
        TempsFort.objects.create(titre="Culte à thème", type="culte", debut=jour, fin=jour, themes=["amour"])
        TempsFort.objects.create(titre="Convention nationale", type="convention", debut=jour, fin=jour)
        TempsFort.objects.create(titre="Prière locale", type="local", debut=jour, fin=jour, eglise=self.eglise,
                                 references=["Jean 3:16"])
        self.assertEqual(moteur.decider(jour)["contexte"], "Convention nationale")  # convention > culte
        local = moteur.parole(jour, self.eglise)
        self.assertEqual((local.eglise, local.contexte, local.cle), (self.eglise, "Prière locale", "JHN.3.16"))
        autre = moteur.parole(jour, self.autre)  # sans temps fort local : parole nationale
        self.assertIsNone(autre.eglise)
        self.assertEqual(autre.contexte, "Convention nationale")
        self.assertEqual(ParoleDuJour.objects.filter(date=jour).count(), 2)

    def test_anti_repetition_puis_plus_ancien(self):
        debut = date(2026, 7, 1)
        cles = [moteur.parole(debut + timedelta(days=i)).cle for i in range(6)]
        self.assertEqual(len(set(cles)), 6)  # 6 passages validés : aucun répété
        septieme = moteur.parole(debut + timedelta(days=6)).cle
        self.assertEqual(septieme, cles[0])  # vivier épuisé : le plus anciennement donné
        self.assertEqual(moteur.parole(debut).cle, cles[0])  # déterministe et enregistré

    def test_changement_d_annee(self):
        theme(2026, titre="Année du témoignage")
        t27 = theme(2027, titre="Année de la moisson", references=["Jean 3:16"])
        self.assertEqual(moteur.themes_actifs(date(2026, 12, 31))[0].titre, "Année du témoignage")
        self.assertEqual(moteur.themes_actifs(date(2027, 1, 1))[0], t27)
        veille = moteur.decider(date(2026, 12, 31))  # aucun passage de veillée ni du thème : sélection quotidienne
        self.assertEqual((veille["source"], veille["contexte"], veille["fond"]), ("quotidien", "Parole du jour", "nuit"))
        d = moteur.decider(date(2027, 1, 1))
        self.assertEqual(d["circonstance"], "nouvel_an")  # fête (référentiel thématique lié)
        self.assertEqual(d["theme"], t27)

    def test_fete_sans_verset_propre_non_annoncee_sur_un_passage_quelconque(self):
        VersetReferentiel.objects.update(statut="propose")
        BibleVerse.objects.filter(book_code="PSA").delete()
        versets("PSA", 23, 1, 3)
        BibleVerse.objects.filter(book_code="PSA").update(text="L'Éternel est mon berger : je ne manquerai de rien, il me conduit.")
        d = moteur.decider(date(2026, 12, 25))
        self.assertEqual((d["source"], d["contexte"], d["fond"]), ("secours", "Parole du jour", "nuit"))

    def test_secours_sans_referentiel_ni_ia(self):
        VersetReferentiel.objects.update(statut="propose")  # rien de validé : sélection automatique
        versets("PSA", 23, 1, 3)
        BibleVerse.objects.filter(book_code="PSA").update(text="L'Éternel est mon berger : je ne manquerai de rien, il me conduit.")
        d = moteur.decider(date(2026, 7, 14))
        self.assertEqual(d["source"], "secours")
        self.assertTrue(d["texte"])

    def test_ancien_verset_du_jour_synchronise(self):
        jour = timezone.localdate()
        versets("ROM", 8, 28)
        VersetDuJourProgramme.objects.create(date=jour, livre="ROM", chapitre=8, verset=28)
        self.assertEqual(moteur.synchroniser_eglises(jour), 2)
        vod = VerseOfDay.objects.get(date=jour, eglise=self.eglise)
        self.assertEqual((vod.reference, vod.context_key), ("Romains 8:28", "VISION:programme"))
        from fidele.vod_service import get_or_create_vod_cache
        self.assertEqual(get_or_create_vod_cache(eglise=self.autre).reference, "Romains 8:28")


class NotificationTests(TestCase):
    def setUp(self):
        referentiel("JHN", 3, 16, themes=["amour"])
        self.a, self.b, self.c = make_user("a"), make_user("b"), make_user("c")
        PreferenceParole.objects.create(user=self.a)  # 06:00
        PreferenceParole.objects.create(user=self.b, heure=time(7, 30))
        PreferenceParole.objects.create(user=self.c, actif=False)

    @mock.patch("abmci.notifications.fcm.is_configured", return_value=True)
    @mock.patch("abmci.notifications.fcm.send_to_topic")
    def test_heure_personnelle_et_deduplication(self, envoi, _conf):
        h = lambda hh, mm: timezone.make_aware(datetime(2026, 7, 14, hh, mm))
        self.assertEqual(services.notifier_paroles(h(5, 45)), 0)
        self.assertEqual(services.notifier_paroles(h(6, 0)), 1)
        self.assertEqual(envoi.call_args.args[0], f"user_{self.a.pk}")
        data = envoi.call_args.kwargs["data"]
        self.assertEqual((data["type"], data["categorie"], data["lien"]), ("verse", "parole_du_jour",
                                                                          "alliance://parole/2026-07-14"))
        self.assertEqual(services.notifier_paroles(h(6, 15)), 0)  # déjà reçue
        self.assertEqual(services.notifier_paroles(h(7, 30)), 1)  # b ; c désactivé
        self.assertEqual(EnvoiParole.objects.filter(date=date(2026, 7, 14)).count(), 2)
        self.assertEqual(services.notifier_paroles(h(11, 0)), 0)  # au-delà du rattrapage de 3 h : rien de nouveau

    @mock.patch("abmci.notifications.fcm.is_configured", return_value=True)
    @mock.patch("abmci.notifications.fcm.send_to_topic")
    def test_passage_2027_lancement_planifie_une_notification_pas_la_nuit(self, envoi, _conf):
        auteur = make_user("pasteur.vision")
        annee = theme(2027, titre="Année de la moisson", references=["Jean 4:35"], valide_par=auteur,
                      publier_fil=True, notifier=True)
        janvier = theme(2027, 1, titre="Semer dans la foi", valide_par=auteur, publier_fil=True, notifier=True)
        fevrier = theme(2027, 2, titre="Février", valide_par=auteur, publier_fil=True, notifier=True)
        h = lambda j, hh, mm=5: timezone.make_aware(datetime.combine(j, time(hh, mm)))
        # Préparés en décembre : invisibles des membres et non lancés avant le 1er janvier
        self.assertFalse(services.visibles(date(2026, 12, 31)).filter(annee=2027).exists())
        self.assertEqual(services.lancer_planifies(h(date(2026, 12, 31), 23)), 0)
        # 1er janvier : visibles dès minuit, mais aucune notification collective la nuit
        self.assertEqual(set(services.visibles(date(2027, 1, 1)).filter(annee=2027)), {annee, janvier})
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(services.lancer_planifies(h(date(2027, 1, 1), 0)), 0)
            self.assertEqual(services.lancer_planifies(h(date(2027, 1, 1), 6)), 2)
        envoi.assert_called_once()  # l'année seule ; janvier publié dans le fil sans seconde notification
        self.assertEqual(envoi.call_args.args[0], "verse")
        self.assertEqual(envoi.call_args.kwargs["title"], "Thème de l'année 2027")
        self.assertEqual(envoi.call_args.kwargs["data"], {"type": "vision", "id": str(annee.pk),
                                                          "lien": f"alliance://vision/{annee.pk}"})
        annee.refresh_from_db(); janvier.refresh_from_db()
        self.assertTrue(annee.publication and janvier.publication)
        self.assertEqual(janvier.publication.contenu, {"type": "vision", "id": str(janvier.pk)})
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(services.lancer_planifies(h(date(2027, 1, 1), 7)), 0)  # une seule fois
            # 1er février : le thème du mois a sa propre notification, à partir de 6 h
            self.assertEqual(services.lancer_planifies(h(date(2027, 2, 1), 6)), 1)
        self.assertEqual(envoi.call_count, 2)
        self.assertEqual(envoi.call_args.kwargs["title"], "Thème du mois · Février 2027")
        fevrier.refresh_from_db()
        self.assertIsNotNone(fevrier.lance_le)

    @mock.patch("abmci.notifications.fcm.is_configured", return_value=False)
    def test_envoi_impossible_retente(self, _conf):
        h = timezone.make_aware(datetime(2026, 7, 14, 6, 0))
        self.assertEqual(services.notifier_paroles(h), 0)
        self.assertFalse(EnvoiParole.objects.exists())  # rien n'est marqué envoyé : nouvel essai au prochain passage

    def test_preferences_api_pas_de_15_minutes(self):
        client = APIClient()
        client.force_authenticate(self.c)
        r = client.put("/api/v2/vision/preferences/", {"actif": True, "heure": "06:52"}, format="json")
        self.assertEqual(r.json(), {"actif": True, "heure": "06:45", "enregistree": True})


class ThemesApiTests(TestCase):
    def setUp(self):
        versets("ISA", 60, 20, 22)
        referentiel("JHN", 3, 16, themes=["amour"])
        self.membre = make_user("membre")
        self.client = APIClient()
        self.client.force_authenticate(self.membre)

    def test_visibilite_archives_et_detail(self):
        jour = timezone.localdate()
        courant = theme(jour.year, exhortation="## Exhortation\nTexte **officiel**.", credo="Je déclare A\nJe déclare B")
        theme(jour.year + 1, titre="Futur")
        theme(jour.year - 1, titre="Passé")
        ThemeSpirituel.objects.create(niveau="mensuel", annee=jour.year, mois=jour.month, titre="Brouillon",
                                      debut=jour.replace(day=1), fin=jour, statut="brouillon")
        r = self.client.get("/api/v2/vision/accueil/").json()
        self.assertEqual(r["annuel"]["id"], courant.pk)
        self.assertIsNone(r["mensuel"])
        self.assertTrue(r["parole"]["texte"])
        self.assertEqual(r["parole"]["partage"]["type"], "verset")
        d = self.client.get(f"/api/v2/vision/themes/{courant.pk}/").json()
        self.assertEqual(d["passages"][0]["texte"], "ISA 60:20 texte ISA 60:21 texte ISA 60:22 texte")
        self.assertEqual(d["credo"], ["Je déclare A", "Je déclare B"])
        self.assertEqual(d["exhortation"][0]["type"], "titre")
        futur = ThemeSpirituel.objects.get(titre="Futur")
        self.assertEqual(self.client.get(f"/api/v2/vision/themes/{futur.pk}/").status_code, 404)
        archives = self.client.get("/api/v2/vision/themes/?archives=1").json()
        self.assertEqual([a["titre"] for a in archives], ["Passé"])
        self.assertEqual(self.client.get(f"/api/v2/vision/parole/?date={jour + timedelta(days=1)}").status_code, 404)
        self.assertEqual(len(self.client.get("/api/v2/vision/parole/historique/").json()), 1)

    def test_carte_de_partage(self):
        from communaute.partage_universel import carte
        t = theme(timezone.localdate().year, titre="Année du témoignage")
        c = carte(None, {"type": "vision", "id": str(t.pk)}, self.membre)
        self.assertEqual(c["titre"], "Année du témoignage")
        self.assertEqual(c["app"], {"ecran": "vision", "id": t.pk})


class ConsoleTests(TestCase):
    def setUp(self):
        versets("ISA", 60, 20, 22)
        versets("JHN", 3, 16)
        self.redacteur = role(make_user("redac", staff=True), "vision.view", "vision.create", "vision.update")
        self.pasteur = role(make_user("pasteur", staff=True), "vision.view", "vision.manage")
        self.client = APIClient()

    def test_circuit_validation_et_lancement(self):
        jour = timezone.localdate()
        self.client.force_login(self.redacteur)
        r = self.client.post("/api/v2/console/vision/themes/", {
            "niveau": "annuel", "annee": jour.year, "titre": "Année du témoignage",
            "references": ["Ésaïe 60:20-22"], "themes": ["temoignage", "inconnu"]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        t = r.json()
        self.assertEqual((t["statut"], t["themes"], t["debut"]), ("brouillon", ["temoignage"], f"{jour.year}-01-01"))
        self.assertEqual(t["exhortation"], [])  # rien d'inventé
        mauvais = self.client.post("/api/v2/console/vision/themes/", {
            "niveau": "mensuel", "annee": jour.year, "mois": 1, "titre": "X", "references": ["Ésaïe 99:1"]},
            format="json")
        self.assertEqual(mauvais.status_code, 400)
        url = f"/api/v2/console/vision/themes/{t['id']}/statut/"
        self.assertEqual(self.client.post(url, {"action": "soumettre"}, format="json").json()["statut"],
                         "en_validation")
        self.assertEqual(self.client.post(url, {"action": "valider"}, format="json").status_code, 403)
        self.client.force_login(self.pasteur)
        self.assertEqual(self.client.post(url, {"action": "valider"}, format="json").json()["statut"], "valide")
        with mock.patch("vision.services._notifier_lancement") as notif, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(f"/api/v2/console/vision/themes/{t['id']}/lancer/").status_code, 200)
        notif.assert_called_once()
        theme_ = ThemeSpirituel.objects.get(pk=t["id"])
        self.assertEqual(theme_.publication.contenu, {"type": "vision", "id": str(t["id"])})
        self.assertEqual(self.client.post(f"/api/v2/console/vision/themes/{t['id']}/lancer/").status_code, 400)
        self.assertFalse(services.a_lancer().exists())  # la tâche planifiée ne relance pas

    def test_calendrier_programmes_et_referentiel(self):
        self.client.force_login(self.redacteur)
        demain = timezone.localdate() + timedelta(days=1)
        r = self.client.post("/api/v2/console/vision/programmes/", {"date": str(demain), "reference": "Jean 3:16",
                                                                     "meditation": "Dieu aime.", "valider": True},
                             format="json")
        self.assertEqual((r.status_code, r.json()["statut"]), (201, "brouillon"))  # pas de validation sans droit
        self.client.force_login(self.pasteur)
        self.client.post(f"/api/v2/console/vision/programmes/{r.json()['id']}/")
        cal = self.client.get(f"/api/v2/console/vision/calendrier/?annee={demain.year}&mois={demain.month}").json()
        jour = next(j for j in cal["jours"] if j["date"] == str(demain))
        self.assertEqual((jour["parole"]["source"], jour["parole"]["reference"]), ("programme", "Jean 3:16"))
        self.assertFalse(ParoleDuJour.objects.filter(date=demain).exists())  # aperçu : rien d'enregistré
        self.client.force_login(self.redacteur)
        imp = self.client.post("/api/v2/console/vision/referentiel/actions/importer/").json()
        self.assertEqual(imp["crees"], 2)  # Jean 3:16 et Ésaïe 60:20-22 présents dans l'édition de test
        self.assertTrue(imp["introuvables"])
        ids = list(VersetReferentiel.objects.values_list("pk", flat=True))
        self.assertEqual(self.client.post("/api/v2/console/vision/referentiel/actions/valider/", {"ids": ids},
                                          format="json").status_code, 403)
        self.client.force_login(self.pasteur)
        self.assertEqual(self.client.post("/api/v2/console/vision/referentiel/actions/valider/", {"ids": ids},
                                          format="json").json()["valides"], 2)

    def test_suggestions_ia_indisponibles(self):
        self.client.force_login(self.redacteur)
        with self.settings(ANTHROPIC_API_KEY="", IA_FOURNISSEUR="anthropic"):
            r = self.client.post("/api/v2/console/vision/referentiel/actions/suggerer/", {"sujet": "Témoignage"},
                                 format="json")
        self.assertEqual(r.status_code, 503)

    def test_temps_fort_local_reserve_a_son_assemblee(self):
        e1, e2 = make_eglise("A"), make_eglise("B")
        local = role(make_user("local", staff=True), "vision.view", "vision.create", eglise=e1)
        self.client.force_login(local)
        corps = {"titre": "Prière", "type": "local", "debut": "2026-07-14"}
        self.assertEqual(self.client.post("/api/v2/console/vision/temps-forts/", {**corps, "eglise": e1.pk},
                                          format="json").status_code, 201)
        self.assertEqual(self.client.post("/api/v2/console/vision/temps-forts/", {**corps, "eglise": e2.pk},
                                          format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/v2/console/vision/temps-forts/", corps, format="json").status_code, 403)


class InitialisationTests(TestCase):
    def test_theme_2026_sans_exhortation_ni_credo(self):
        versets("ISA", 60, 20, 22)
        call_command("initialiser_vision", "--annee", "2026", stdout=mock.MagicMock())
        call_command("initialiser_vision", "--annee", "2026", stdout=mock.MagicMock())  # idempotent
        t = ThemeSpirituel.objects.get(annee=2026)
        self.assertEqual((t.titre, t.references, t.exhortation, t.credo, t.statut, t.publier_fil, t.notifier),
                         ("Année du témoignage", ["Ésaïe 60:20-22"], "", "", "en_validation", False, False))


class RolesTests(TestCase):
    def test_permissions_ajoutees_aux_roles_existants(self):
        self.assertIn("vision.manage", AccessRole.objects.get(code="admin_national").permissions)
        self.assertIn("vision.manage", AccessRole.objects.get(code="pasteur").permissions)
        self.assertNotIn("vision.manage", AccessRole.objects.get(code="admin_local").permissions)
        self.assertNotIn("vision.view", AccessRole.objects.get(code="super_admin").permissions)


class PortailTests(TestCase):
    def test_page_publique_du_theme(self):
        versets("ISA", 60, 20, 22)
        t = theme(timezone.localdate().year, titre="Année du témoignage")
        brouillon = theme(timezone.localdate().year + 1, statut="brouillon")
        r = APIClient().get(f"/api/v2/portail/vision/{t.pk}/")
        self.assertEqual((r.status_code, r.json()["titre"]), (200, "Année du témoignage"))
        self.assertEqual(APIClient().get(f"/api/v2/portail/vision/{brouillon.pk}/").status_code, 404)
        from portail.seo import meta_pour
        from django.test import RequestFactory
        m = meta_pour(RequestFactory().get("/portail/vision/"), f"vision/{t.pk}")
        self.assertEqual((m.titre, m.statut), ("Année du témoignage", 200))
        self.assertEqual(meta_pour(RequestFactory().get("/"), f"vision/{brouillon.pk}").statut, 404)


class EnvoiAssembleeTests(TestCase):
    """Ancien envoi du verset du jour par assemblée : condition excluant « parole_perso », repli sur le topic."""

    def setUp(self):
        self.eglise = make_eglise("Plateau")
        VerseOfDay.objects.create(date=timezone.localdate(), eglise=self.eglise, text="Texte", reference="Jean 3:16")

    @mock.patch("abmci.tasks.send_verse_to_eglise_topic")
    @mock.patch("abmci.notifications.fcm.send_condition")
    def test_condition_puis_repli_si_refusee(self, condition, topic):
        from abmci.tasks import send_daily_vod
        self.assertEqual(send_daily_vod.apply().get()["sent"], 1)
        self.assertIn("!('parole_perso' in topics)", condition.call_args.args[0])
        topic.assert_not_called()
        VerseOfDay.objects.update(notified_at=None)
        condition.side_effect = ValueError("INVALID_ARGUMENT")
        self.assertEqual(send_daily_vod.apply().get()["sent"], 1)
        self.assertEqual(topic.call_args.args[0], self.eglise.pk)
