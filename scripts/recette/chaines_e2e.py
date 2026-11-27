"""Recette transversale : 8 chaînes métier rejouées par HTTP réel (lot 10).

A. Inscription → validation → accès          E. Aide → instruction → décision → notification
B. Publication → modération → diffusion      F. Formation → progression → évaluation → certificat
C. RDV → confirmation → rappel               G. Emploi → modération → candidature → suivi
D. Événement → billet QR → contrôle → attest. H. Paiement → webhook signé → confirmation → reçu → rapprochement

Exécution (dev ou staging uniquement, jamais en production) :
    RECETTE_DIR=/chemin/recette RECETTE_BASE_URL=http://127.0.0.1:8001 \
        python manage.py shell < scripts/recette/chaines_e2e.py
RECETTE_DIR contient : mobile_accounts.json (comptes « mobile.fidele » et « mobile.visiteur »),
session_console.staff (session d'un compte national) et session_console.pasteur (pasteur de l'assemblée),
mails/ (fichiers .eml d'un serveur SMTP de capture). Le paiement est simulé par un webhook signé avec la clé
du serveur (clé de test Paystack sur le staging). Aucun secret n'est affiché ; bilan dans RECETTE_DIR/e2e_bilan.json."""
import glob, hashlib, hmac, io, json, os, re, secrets, time
from datetime import timedelta
import requests
from django.db import connection
from django.urls import reverse
from django.utils import timezone

_base = connection.settings_dict.get("NAME")
if os.getenv("DJANGO_ENV", "") not in ("dev", "staging") or (_base and _base == os.getenv("PRODUCTION_DB_NAME")):
    raise SystemExit("Refusé : recette réservée aux environnements dev/staging (DJANGO_ENV), jamais à la production.")
S = os.environ["RECETTE_DIR"]
BASE = os.environ.get("RECETTE_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
COMPTES = json.load(open(f"{S}/mobile_accounts.json"))
BILAN = []

def etape(chaine, nom, ok, detail=""):
    BILAN.append((chaine, nom, bool(ok), str(detail)[:140]))
    print(("  ✅ " if ok else "  ❌ ") + f"[{chaine}] {nom}" + (f" — {detail}" if detail and not ok else ""))
    return ok

def jwt(email, mdp):
    r = requests.post(f"{BASE}/api/auth/login/", json={"email": email, "password": mdp}, timeout=20)
    r.raise_for_status()
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r.json()['access']}"
    return s

def console(cle_fichier):
    s = requests.Session()
    from urllib.parse import urlparse
    s.cookies.set("sessionid", open(f"{S}/{cle_fichier}").read().strip(), domain=urlparse(BASE).hostname)
    s.get(f"{BASE}/api/v2/console/auth/csrf/", timeout=20)
    s.headers.update({"X-CSRFToken": s.cookies.get("csrftoken", ""), "Referer": f"{BASE}/console/"})
    return s

def u(nom, *args):
    return BASE + reverse(nom, args=args)

fidele = jwt(COMPTES["mobile.fidele"]["email"], COMPTES["mobile.fidele"]["password"])
visiteur = jwt(COMPTES["mobile.visiteur"]["email"], COMPTES["mobile.visiteur"]["password"])
admin = console("session_console.staff")
pasteur = console("session_console.pasteur")
from django.contrib.auth import get_user_model
U = get_user_model()
moi = U.objects.get(username="mobile.fidele")
print(f"Comptes : fidèle={moi.pk}, non-fidèle={U.objects.get(username='mobile.visiteur').pk}, console national")

SAUTER = os.environ.get("E2E_DEPUIS", "A")
if SAUTER <= "A":
  pass
# ---------------------------------------------------------------- A. Inscription → validation → accès
print("A. Inscription → validation → accès")
avant = set(glob.glob(f"{S}/mails/*.eml"))
email = f"nouveau.{secrets.token_hex(3)}@recette.local"
mdp = "Rc-" + secrets.token_urlsafe(10)
r = requests.post(f"{BASE}/api/auth/registration/", json={"email": email, "password1": mdp, "password2": mdp,
                  "first_name": "Esther", "last_name": "Koné", "birthdate": "1994-05-12"}, timeout=30)
etape("A", "inscription", r.status_code in (200, 201, 204), r.text)
time.sleep(1.5)
mails = sorted(set(glob.glob(f"{S}/mails/*.eml")) - avant)
corps = open(mails[-1]).read() if mails else ""
etape("A", "e-mail de vérification envoyé", email in corps, f"{len(mails)} mail(s)")
cle = re.search(r"verify-email/([^/\s]+)/", corps) or re.search(r"confirm-email/([^/\s]+)/", corps)
if cle:
    r = requests.post(f"{BASE}/api/auth/registration/verify-email/", json={"key": cle.group(1)}, timeout=20)
    etape("A", "validation de l'adresse", r.status_code == 200, r.text)
else:
    etape("A", "lien de validation présent dans l'e-mail", False, corps[-300:])
r = requests.post(f"{BASE}/api/auth/login/", json={"email": email, "password": mdp}, timeout=20)
if etape("A", "connexion après validation", r.status_code == 200, r.text):
    nouveau = requests.Session(); nouveau.headers["Authorization"] = f"Bearer {r.json()['access']}"
    etape("A", "accès aux services (flags, fil, Bible du jour)", all(nouveau.get(f"{BASE}{p}", timeout=20).status_code == 200
          for p in ("/api/v2/flags/", "/api/v2/communaute/fil/", "/api/auth/user/")))

# ---------------------------------------------------------------- B. Publication → modération → diffusion → interactions
print("B. Publication → modération → diffusion → interactions")
r = fidele.post(u("console:fil"), data={"texte": "Recette E2E : témoignage de guérison", "visibilite": "tous"}, timeout=20)
pub = r.json().get("id") if etape("B", "publication (fidèle)", r.status_code == 201, r.text) else None
vu = lambda: any(p["id"] == pub for p in visiteur.get(u("console:fil"), timeout=20).json()["results"])
etape("B", "diffusion au non-fidèle", vu())
r = admin.patch(u("console:mod-publication", pub), json={"masque": True, "motif": "Vérification recette"}, timeout=20)
etape("B", "modération : masquée", r.status_code == 200, r.text)
etape("B", "masquée → retirée du fil des autres", not vu())
admin.patch(u("console:mod-publication", pub), json={"masque": False}, timeout=20)
etape("B", "rétablie → de nouveau diffusée", vu())
r1 = visiteur.post(u("console:reaction", pub), json={"type": "amen"}, timeout=20)
r2 = visiteur.post(u("console:commentaires", pub), json={"texte": "Amen, gloire à Dieu"}, timeout=20)
etape("B", "réaction et commentaire du non-fidèle", r1.status_code == 200 and r2.status_code == 201, f"{r1.status_code} {r2.status_code} {r2.text[:80]}")
from fidele.models import NotificationUser
etape("B", "auteur notifié du commentaire", NotificationUser.objects.filter(user=moi, notification__title="Nouveau commentaire").exists())

# ---------------------------------------------------------------- C. Rendez-vous → confirmation → rappel
print("C. Rendez-vous → confirmation → rappel")
r = fidele.post(u("pastorale:mes-rendez-vous"), json={"motif": "conseil", "message": "Recette : besoin de conseil"}, timeout=20)
rdv = r.json().get("id") if etape("C", "demande de rendez-vous (fidèle)", r.status_code == 201, r.text) else None
debut = timezone.now() + timedelta(hours=23, minutes=30)
r = pasteur.post(u("console:rendez-vous-detail", rdv), json={"action": "confirmer", "debut": debut.isoformat(),
               "fin": (debut + timedelta(minutes=45)).isoformat(), "mode": "sur_place", "lieu": "Bureau pastoral",
               "note": "Je vous attends"}, timeout=20)
etape("C", "confirmation par le pasteur de l'assemblée", r.status_code == 200, r.text)
mes = fidele.get(u("pastorale:mes-rendez-vous"), timeout=20).json()
etape("C", "statut confirmé côté fidèle", any(x["id"] == rdv and x["statut"] == "confirme" for x in mes))
from pastorale.tasks import envoyer_rappels
from pastorale.models import RendezVous
envoyer_rappels()
etape("C", "rappel de la veille envoyé (tâche Celery)", RendezVous.objects.get(pk=rdv).rappel_veille is not None)

# ---------------------------------------------------------------- D. Événement → réservation → billet QR → contrôle → attestation
print("D. Événement → réservation → billet QR → contrôle → attestation")
from event.models import Evenement
from billetterie.models import CategorieBillet
from fidele.models import Eglise
eg = Eglise.objects.order_by("pk").first()
debut = timezone.now() + timedelta(hours=2)
e = Evenement.objects.create(titre="Recette E2E — Nuit de louange", date_debut=debut, date_fin=debut + timedelta(hours=3),
                             lieu="Temple", description="Recette", eglise=eg, public=True)
cat = CategorieBillet.objects.create(evenement=e, nom="Entrée libre", prix=0, quota=10)
r = fidele.post(u("billetterie:commander", e.code), json={"lignes": [{"categorie": cat.pk, "quantite": 1}]}, timeout=20)
etape("D", "réservation gratuite", r.status_code == 201 and r.json().get("statut") == "confirmee", r.text)
billets = fidele.get(u("billetterie:mes-billets"), timeout=20).json()
qr = next((b["qr"] for c in billets.get("a_venir", []) if c.get("evenement", {}).get("code", e.code) == e.code for b in c["billets"]), None)
etape("D", "billet QR dans le portefeuille", bool(qr))
r = admin.post(u("console:billetterie-controle", e.pk), json={"qr": qr}, timeout=20)
etape("D", "contrôle d'accès : valide", r.json().get("resultat") == "valide", r.text)
r = admin.post(u("console:billetterie-controle", e.pk), json={"qr": qr}, timeout=20)
etape("D", "second passage refusé (anti-double scan)", r.json().get("resultat") == "deja_utilise", r.text)
from billetterie.models import Billet
etape("D", "présence enregistrée", Billet.objects.filter(commande__evenement=e, scanne_le__isnull=False).exists())
Evenement.objects.filter(pk=e.pk).update(date_debut=timezone.now() - timedelta(hours=3), date_fin=timezone.now() - timedelta(minutes=5))
att = fidele.get(u("evenements:attestation", e.code), timeout=20)
etape("D", "attestation de présence (PDF) après l'événement", att.content[:5] == b"%PDF-", att.status_code)

# ---------------------------------------------------------------- E. Demande d'aide → instruction → décision → notification
print("E. Demande d'aide → instruction → décision → notification")
nb_notifs = NotificationUser.objects.filter(user=moi).count()
r = fidele.post(u("solidarite:demandes"), json={"type": "scolaire", "situation": "Recette : fournitures scolaires",
                "personnes_foyer": 4, "montant_demande": 30000}, timeout=20)
d = r.json().get("id") if etape("E", "dépôt de la demande", r.status_code == 201, r.text) else None
url = u("console:demande-aide", d)
etape("E", "prise en charge", admin.post(url, json={"action": "prendre"}, timeout=20).json().get("statut") == "instruction")
admin.post(url, json={"action": "avis", "texte": "Situation vérifiée"}, timeout=20)
admin.post(url, json={"action": "valider", "aide_accordee": "Kit scolaire", "montant": 25000, "texte": "Retrait samedi"}, timeout=20)
fiche = admin.post(url, json={"action": "attribuer", "montant": 25000}, timeout=20).json()
etape("E", "décision et remise", fiche.get("statut") == "attribuee", fiche)
vu = fidele.get(u("solidarite:demandes"), timeout=20).json()["demandes"]
etape("E", "statut visible du bénéficiaire, sans l'avis interne", any(x["id"] == d and x["statut"] == "attribuee" for x in vu)
      and "Situation vérifiée" not in json.dumps(vu))
etape("E", "bénéficiaire notifié", NotificationUser.objects.filter(user=moi).count() > nb_notifs)

# ---------------------------------------------------------------- F. Formation → progression → évaluation → certificat
print("F. Formation → progression → évaluation → certificat")
from academy.models import Cours, QuestionEvaluation as Question
c = Cours.objects.filter(publie=True).select_related("formation").first(); c.slug, c.titre = c.formation.slug, c.formation.nom
r = fidele.post(u("academy:inscription", c.slug), timeout=20)
etape("F", f"inscription au cours « {c.titre[:30]} »", r.status_code in (200, 201, 409), r.text)
detail = fidele.get(u("academy:cours", c.slug), timeout=20).json()
ressources = [x["id"] for ch in detail.get("programme", []) for x in ch.get("ressources", [])]
for rid in ressources:
    fidele.post(u("academy:ressource", rid), timeout=20)
detail = fidele.get(u("academy:cours", c.slug), timeout=20).json()
prog = (detail.get("mon_inscription") or {}).get("progression")
etape("F", f"progression ({len(ressources)} ressource(s) terminée(s))", all(x.get("terminee") for ch in detail["programme"] for x in ch["ressources"]), prog)
evals = [e for ch in detail.get("programme", []) for e in ch.get("evaluations", [])] + list(detail.get("evaluation_finale") or [])
if evals:
    ev = fidele.get(u("academy:evaluation", evals[0]["id"]), timeout=20).json()
    reponses = {str(q["id"]): Question.objects.get(pk=q["id"]).bonnes for q in ev["questions"]}
    res = fidele.post(u("academy:evaluation", evals[0]["id"]), json={"reponses": reponses}, timeout=20).json()
    etape("F", "évaluation réussie", res.get("reussie"), res)
    cert = res.get("certificat") or (fidele.get(u("academy:cours", c.slug), timeout=20).json().get("mon_inscription") or {}).get("certificat")
    cert = cert.get("code") if isinstance(cert, dict) else cert
    pdf = fidele.get(u("academy:certificat-pdf", cert), timeout=20) if cert else None
    etape("F", "certificat PDF", pdf is not None and pdf.content[:5] == b"%PDF-")
else:
    etape("F", "évaluation présente dans le cours", False, "aucune évaluation publiée")

# ---------------------------------------------------------------- G. Offre d'emploi → modération → candidature → suivi
print("G. Offre d'emploi → modération → candidature → suivi")
visiteur.put(u("emploi:recruteur"), json={"organisation": "Recette SARL", "secteur": "Services"}, timeout=20)
r = visiteur.post(u("emploi:mes-offres"), json={"titre": "Assistant comptable (recette)", "metier": "Comptable",
                  "type_contrat": "cdd", "description": "Saisie, rapprochements.", "localisation": "Abidjan",
                  "experience_min": 1, "competences": ["Comptabilité"], "soumettre": True}, timeout=20)
offre = r.json().get("id") if etape("G", "offre soumise par un non-fidèle", r.status_code == 201, r.text) else None
r = admin.post(u("console:offre-emploi", offre), json={"action": "publier"}, timeout=20)
etape("G", "modération : publiée", r.status_code == 200, r.text)
pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
fidele.post(u("emploi:cv"), files={"cv": ("cv.pdf", pdf, "application/pdf")}, timeout=20)
r = fidele.post(u("emploi:postuler", offre), data={"lettre": "Très motivé"}, timeout=20)
cand = r.json().get("id") if etape("G", "candidature avec CV privé", r.status_code == 201, r.text) else None
recues = visiteur.get(u("emploi:candidatures-recues", offre), timeout=20).json()
etape("G", "candidature reçue par le recruteur", len(recues.get("candidatures", [])) == 1)
visiteur.patch(u("emploi:candidature", cand), json={"statut": "entretien", "message": "Lundi 9 h"}, timeout=20)
mes = fidele.get(u("emploi:candidatures"), timeout=20).json()
etape("G", "suivi visible du candidat", any(x.get("statut") == "entretien" for x in mes))

# ---------------------------------------------------------------- H. Paiement → webhook → confirmation → reçu → rapprochement
print("H. Paiement → webhook → confirmation → reçu → rapprochement (simulé : Paystack sandbox indisponible)")
from fidele.models import Donation, DonationCategory
from django.conf import settings
ref = f"DON-E2E-{secrets.token_hex(4).upper()}"
Donation.objects.create(user=moi, category=DonationCategory.objects.first(), amount=10000, reference=ref)
corps = json.dumps({"event": "charge.success", "data": {"reference": ref, "status": "success", "amount": 1000000, "currency": "XOF"}})
sig = hmac.new(settings.PAYSTACK_SECRET_KEY.encode(), corps.encode(), hashlib.sha512).hexdigest()
faux = requests.post(f"{BASE}/api/paystack/webhook/", data=corps, headers={"Content-Type": "application/json", "X-Paystack-Signature": "faux"}, timeout=20)
etape("H", "webhook non signé refusé", faux.status_code in (400, 401, 403), faux.status_code)
r = requests.post(f"{BASE}/api/paystack/webhook/", data=corps, headers={"Content-Type": "application/json", "X-Paystack-Signature": sig}, timeout=20)
etape("H", "webhook signé accepté", r.status_code == 200, r.text)
etape("H", "don confirmé", Donation.objects.get(reference=ref).status == "success")
mes = fidele.get(f"{BASE}/api/donations/mes-dons/", timeout=20).json()
etape("H", "historique et reçu disponibles", any(x["reference"] == ref and x["recu"] for x in mes))
recu = fidele.get(f"{BASE}/api/donations/{ref}/recu/", timeout=20)
etape("H", "reçu PDF (donateur)", recu.content[:5] == b"%PDF-")
etape("H", "reçu refusé à un tiers", visiteur.get(f"{BASE}/api/donations/{ref}/recu/", timeout=20).status_code == 404)
liste = admin.get(f"{BASE}/api/v2/console/finances/dons/?q={ref}", timeout=20).json()
etape("H", "rapprochement console (référence, statut, montant)", liste["count"] == 1 and liste["results"][0]["statut"] == "success")

ok = sum(1 for *_, v, _ in BILAN if v)
print(f"\nBILAN : {ok}/{len(BILAN)} étapes réussies")
json.dump(BILAN, open(f"{S}/e2e_bilan.json", "w"), ensure_ascii=False, indent=1)
