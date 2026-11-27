"""Billetterie — règles métier, partagées par l'application, le portail, la console, le webhook et les tâches.

- Quotas : la ligne de chaque catégorie est verrouillée (SELECT … FOR UPDATE, par ordre de clé) pendant le
  décompte et la réservation : deux acheteurs simultanés ne peuvent pas dépasser le quota.
- Réservation temporaire : une commande payante garde ses places 15 minutes ; au-delà, elle expire et les
  places sont libérées (tâche périodique).
- Paiement : confirmé uniquement par le webhook signé, la vérification serveur ou le rapprochement, montant
  et devise contrôlés ; chaque traitement est idempotent (commande verrouillée, statut vérifié).
- Paiement reçu après expiration : places réattribuées si elles sont encore libres, sinon commande « à
  rembourser » (jamais de billet au-delà du quota).
- Contrôle : QR signé (clé du serveur) ; le passage valide → utilisé est une mise à jour atomique
  conditionnelle : un billet ne peut être validé qu'une fois, même scanné simultanément sur deux appareils."""
import logging
import secrets
from datetime import timedelta

from django.core import signing
from django.db import transaction
from django.utils import timezone

from abmci.services.notifier import notifier_apres_commit
from abmci.services.paystack import make_reference, ps_refund, ps_verify, to_base_units

from .models import Billet, CategorieBillet, Commande, Scan

logger = logging.getLogger(__name__)

SEL_QR = "billetterie.billet"
DUREE_RESERVATION = timedelta(minutes=15)
MAX_EN_ATTENTE = 2  # commandes non payées simultanées par personne et par événement (anti-accaparement)
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
C, B = Commande.Statut, Billet.Statut
PAYEES = (C.PAYEE, C.CONFIRMEE, C.A_REMBOURSER, C.REMBOURSEE)


class Refus(Exception):
    def __init__(self, message, statut=400):
        super().__init__(message)
        self.message, self.statut = message, statut


def notifier(ids, titre, corps, commande):
    notifier_apres_commit(ids, "BILLETTERIE", titre, corps, {"reference": commande.reference})


def nouveau_code():
    return "".join(secrets.choice(ALPHABET) for _ in range(10))


def qr_billet(billet):
    return signing.Signer(salt=SEL_QR).sign(billet.code)


def code_du_qr(texte, manuel=False):
    texte = (texte or "").strip()
    if manuel:
        code = texte.upper().replace(" ", "").replace("-", "")
        return code if 8 <= len(code) <= 16 and code.isalnum() else None
    try:
        return signing.Signer(salt=SEL_QR).unsign(texte)
    except signing.BadSignature:
        return None


def en_vente(cat, maintenant=None):
    maintenant = maintenant or timezone.now()
    return bool(cat.active and (cat.vente_debut is None or cat.vente_debut <= maintenant)
                and (cat.vente_fin is None or cat.vente_fin >= maintenant) and cat.evenement.date_fin >= maintenant)


def places_prises(categorie_id):
    return Billet.objects.filter(categorie_id=categorie_id, statut__in=Billet.OCCUPENT).count()


def journaliser(c, evenement, **details):
    c.journal = (c.journal or [])[-40:] + [{"date": timezone.now().isoformat(), "evenement": evenement, **details}]


def reserver(user, evenement, lignes, titulaire="", source="portail"):
    """lignes : {categorie_id: quantité}. Renvoie la commande (confirmée si gratuite, sinon en attente)."""
    lignes = {int(k): int(v) for k, v in lignes.items() if int(v) > 0}
    if not lignes:
        raise Refus("Choisissez au moins un billet.")
    maintenant = timezone.now()
    with transaction.atomic():
        if Commande.objects.filter(user=user, evenement=evenement, statut=C.EN_ATTENTE,
                                   expire_le__gt=maintenant).count() >= MAX_EN_ATTENTE:
            raise Refus("Vous avez déjà des réservations en attente de paiement pour cet événement.", 429)
        # Verrou des catégories, toujours dans le même ordre (pas d'interblocage entre commandes)
        cats = list(CategorieBillet.objects.select_for_update().select_related("evenement")
                    .filter(evenement=evenement, pk__in=lignes).order_by("pk"))
        if len(cats) != len(lignes):
            raise Refus("Catégorie de billet inconnue.")
        devises = {c.devise for c in cats if c.prix}
        if len(devises) > 1:
            raise Refus("Commandez séparément des billets de devises différentes.")
        montant = 0
        for cat in cats:
            qte = lignes[cat.pk]
            if not en_vente(cat, maintenant):
                raise Refus(f"La vente « {cat.nom} » n'est pas ouverte.")
            if qte > cat.max_par_commande:
                raise Refus(f"{cat.max_par_commande} billet(s) « {cat.nom} » au maximum par commande.")
            restantes = cat.quota - places_prises(cat.pk)
            if qte > restantes:
                raise Refus(f"Plus que {max(restantes, 0)} place(s) « {cat.nom} ».", 409)
            montant += cat.prix * qte
        gratuite = montant == 0
        commande = Commande.objects.create(
            reference=make_reference("BIL"), user=user, evenement=evenement, montant=montant,
            devise=devises.pop() if devises else "XOF", source=source,
            statut=C.CONFIRMEE if gratuite else C.EN_ATTENTE,
            expire_le=None if gratuite else maintenant + DUREE_RESERVATION)
        journaliser(commande, "reservation", montant=montant)
        commande.save(update_fields=["journal"])
        Billet.objects.bulk_create([
            Billet(commande=commande, categorie=cat, code=nouveau_code(), titulaire=titulaire[:160],
                   statut=B.VALIDE if gratuite else B.RESERVE)
            for cat in cats for _ in range(lignes[cat.pk])])
        if gratuite:
            notifier({user.pk}, "Vos billets sont prêts", f"{evenement.titre} — Mes billets", commande)
    return commande


def _reattribuer(c):
    """Paiement tardif : réactive les billets si les places sont encore libres (catégories verrouillées)."""
    billets = list(c.billets.all())
    besoin = {}
    for b in billets:
        besoin[b.categorie_id] = besoin.get(b.categorie_id, 0) + 1
    cats = CategorieBillet.objects.select_for_update().filter(pk__in=besoin).order_by("pk")
    if any(besoin[cat.pk] > cat.quota - places_prises(cat.pk) for cat in cats):
        return False
    Billet.objects.filter(commande=c).update(statut=B.VALIDE)
    return True


def confirmer(reference, montant_base, devise=None, origine="webhook"):
    """Paiement confirmé par Paystack. Idempotent ; ne fait jamais confiance au montant annoncé par le client."""
    with transaction.atomic():
        c = Commande.objects.select_for_update().select_related("evenement").filter(reference=reference).first()
        if c is None or c.statut in PAYEES:
            return c
        if str(montant_base) != str(to_base_units(c.montant)) or (devise and devise.upper() != c.devise):
            journaliser(c, "montant_incoherent", origine=origine, recu=str(montant_base), devise=devise)
            c.save(update_fields=["journal"])
            logger.warning("Billetterie : montant incohérent pour %s (%s)", reference, origine)
            return c
        if c.statut == C.EN_ATTENTE:
            Billet.objects.filter(commande=c, statut=B.RESERVE).update(statut=B.VALIDE)
            c.statut = C.PAYEE
        elif _reattribuer(c):
            c.statut = C.PAYEE
        else:
            c.statut = C.A_REMBOURSER
        c.payee_le = timezone.now()
        journaliser(c, "paiement", origine=origine, statut=c.statut)
        c.save(update_fields=["statut", "payee_le", "journal"])
        if c.statut == C.PAYEE:
            notifier({c.user_id}, "Paiement confirmé — vos billets sont prêts", c.evenement.titre, c)
        else:
            notifier({c.user_id}, "Paiement reçu après expiration",
                     "Les places ont été réattribuées : vous serez remboursé.", c)
    return c


def liberer(reference, statut, origine, motif=""):
    """Échec, abandon, expiration ou annulation d'une commande non payée : places libérées. Idempotent."""
    with transaction.atomic():
        c = Commande.objects.select_for_update().filter(reference=reference).first()
        if c is None or c.statut != C.EN_ATTENTE:
            return c
        Billet.objects.filter(commande=c, statut=B.RESERVE).update(statut=B.ANNULE)
        c.statut = statut
        journaliser(c, statut, origine=origine, motif=motif)
        c.save(update_fields=["statut", "journal"])
    return c


def annuler_gratuite(c):
    with transaction.atomic():
        c = Commande.objects.select_for_update().select_related("evenement").get(pk=c.pk)
        if c.statut != C.CONFIRMEE or c.evenement.date_debut <= timezone.now():
            raise Refus("Ces billets ne peuvent plus être annulés.")
        if c.billets.filter(statut=B.UTILISE).exists():
            raise Refus("Un billet a déjà été utilisé.")
        Billet.objects.filter(commande=c).update(statut=B.ANNULE)
        c.statut = C.ANNULEE
        journaliser(c, "annulation", origine="titulaire")
        c.save(update_fields=["statut", "journal"])
    return c


def expirer_reservations():
    maintenant, n = timezone.now(), 0
    for ref in Commande.objects.filter(statut=C.EN_ATTENTE, expire_le__lt=maintenant).values_list("reference", flat=True)[:500]:
        c = liberer(ref, C.EXPIREE, "expiration")
        if c and c.statut == C.EXPIREE:
            n += 1
    return n


def verifier(reference, origine="verification"):
    """Vérification serveur auprès de Paystack (retour de paiement, rapprochement)."""
    try:
        r = ps_verify(reference)
        donnees = (r.json() or {}).get("data") or {}
    except Exception:
        logger.exception("Billetterie : vérification Paystack impossible pour %s", reference)
        return None
    if r.status_code == 200 and donnees.get("status") == "success":
        return confirmer(reference, donnees.get("amount"), donnees.get("currency"), origine)
    if donnees.get("status") in ("failed", "abandoned", "reversed"):
        return liberer(reference, C.ECHOUEE, origine, donnees.get("status"))
    return Commande.objects.filter(reference=reference).first()


def rapprocher():
    """Rapprochement quotidien : commandes restées en attente, ou expirées/échouées récemment, revérifiées
    auprès de Paystack ; renvoie le bilan (dont les paiements à rembourser)."""
    maintenant = timezone.now()
    a_verifier = (Commande.objects.filter(montant__gt=0, payee_le__isnull=True)
                  .filter(statut__in=[C.EN_ATTENTE, C.EXPIREE, C.ECHOUEE], created_at__gte=maintenant - timedelta(days=3),
                          created_at__lte=maintenant - timedelta(minutes=10)).values_list("reference", flat=True)[:300])
    bilan = {"verifiees": 0, "payees": 0, "a_rembourser": 0}
    for ref in a_verifier:
        c = verifier(ref, origine="rapprochement")
        bilan["verifiees"] += 1
        if c and c.statut == C.PAYEE:
            bilan["payees"] += 1
    bilan["a_rembourser"] = Commande.objects.filter(statut=C.A_REMBOURSER).count()
    if bilan["payees"] or bilan["a_rembourser"]:
        logger.warning("Rapprochement billetterie : %s", bilan)
    return bilan


def rembourser(commande_id, par):
    """Remboursement Paystack (sandbox en test) d'une commande payée dont aucun billet n'a servi."""
    with transaction.atomic():
        c = Commande.objects.select_for_update().select_related("evenement").get(pk=commande_id)
        if c.statut not in (C.PAYEE, C.A_REMBOURSER):
            raise Refus("Seule une commande payée peut être remboursée.")
        if c.billets.filter(statut=B.UTILISE).exists():
            raise Refus("Un billet de cette commande a déjà été utilisé.")
        try:
            r = ps_refund(c.reference)
            ok = r.status_code in (200, 201) and (r.json() or {}).get("status")
        except Exception:
            logger.exception("Billetterie : remboursement Paystack impossible pour %s", c.reference)
            ok = False
        if not ok:
            raise Refus("Le service de paiement a refusé le remboursement. Réessayez plus tard.", 502)
        Billet.objects.filter(commande=c).update(statut=B.ANNULE)
        c.statut, c.rembourse_le = C.REMBOURSEE, timezone.now()
        journaliser(c, "remboursement", par=par.pk)
        c.save(update_fields=["statut", "rembourse_le", "journal"])
        notifier({c.user_id}, "Remboursement effectué", f"{c.evenement.titre} — {c.montant} {c.devise}", c)
    return c


MESSAGES = {
    "valide": "Entrée validée.",
    "deja_utilise": "Billet déjà utilisé.",
    "annule": "Billet annulé ou remboursé.",
    "non_paye": "Billet non payé.",
    "autre_evenement": "Billet d'un autre événement.",
    "invalide": "QR code non reconnu ou falsifié.",
}


def controler(texte, evenement, controleur, manuel=False):
    """Contrôle d'accès : validation unique et atomique ; chaque tentative est journalisée."""
    code = code_du_qr(texte, manuel)
    b = (Billet.objects.select_related("categorie", "commande__user").filter(code=code).first() if code else None)
    if b is None:
        resultat = "invalide"
    elif b.categorie.evenement_id != evenement.pk:
        resultat = "autre_evenement"
    elif Billet.objects.filter(pk=b.pk, statut=B.VALIDE).update(statut=B.UTILISE, scanne_le=timezone.now(),
                                                                 scanne_par=controleur):
        resultat = "valide"
        b.refresh_from_db()
        marquer_presence(b, evenement)
    else:
        b.refresh_from_db()
        resultat = {B.UTILISE: "deja_utilise", B.RESERVE: "non_paye"}.get(b.statut, "annule")
    Scan.objects.create(billet=b, controleur=controleur, resultat=("manuel:" if manuel else "") + resultat)
    data = {"resultat": resultat, "message": MESSAGES[resultat], "ok": resultat == "valide"}
    if b and resultat in ("valide", "deja_utilise"):
        data.update({"categorie": b.categorie.nom, "titulaire": b.titulaire or (
            b.commande.user.get_full_name() or b.commande.user.username).strip(), "code": b.code,
            "scanne_le": b.scanne_le})
    return data


def marquer_presence(billet, evenement):
    """Présence enregistrée pour un fidèle (attestation de présence, statistiques de l'événement)."""
    fidele = getattr(billet.commande.user, "fidele", None)
    if not fidele:
        return
    try:
        from event.models import ParticipationEvenement
        with transaction.atomic():
            ParticipationEvenement.objects.update_or_create(fidele=fidele, evenement=evenement,
                                                            defaults={"qr_code_scanned": True})
    except Exception:
        logger.exception("Présence non enregistrée pour le billet %s", billet.pk)
