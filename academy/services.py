"""Alliance Academy — règles : accès, progression, correction des évaluations, délivrance du certificat."""
import secrets

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from abmci.services.notifier import notifier_apres_commit
from rbac.services import resolve_grants

from .models import Certificat, Inscription, Progression, Ressource, Tentative


def peut_gerer(user, cours, grants=None):
    """Formateur du cours (ou du parcours), ou responsable `formation.update` de l'assemblée (national sinon)."""
    if not user or not user.is_authenticated:
        return False
    if cours.formation.formateur_principal_id == user.pk or cours.formateurs.filter(pk=user.pk).exists():
        return True
    g = grants or resolve_grants(user)
    return g.has("formation.update", cours.eglise_id) if cours.eglise_id else g.is_national("formation.update")


def peut_suivre(user, cours):
    """Cours ouvert à tous, ou réservé aux fidèles (de l'assemblée du cours s'il en a une)."""
    if cours.ouvert_a_tous:
        return True
    fidele = getattr(user, "fidele", None)
    eglise = getattr(fidele, "eglise_id", None)
    return bool(eglise and (cours.eglise_id is None or cours.eglise_id == eglise))


def progression(inscription, ressources_total=None, evaluations=None):
    cours = inscription.cours
    total_r = ressources_total if ressources_total is not None else Ressource.objects.filter(chapitre__cours=cours).count()
    evaluations = evaluations if evaluations is not None else list(cours.evaluations.all())
    faites = inscription.progressions.count()
    reussies = len(evaluations_reussies(inscription))
    total = total_r + len(evaluations)
    return round((faites + reussies) * 100 / total) if total else 0


def evaluations_reussies(inscription):
    return set(inscription.tentatives.filter(reussie=True).values_list("evaluation_id", flat=True))


def corriger(evaluation, reponses, seuil):
    """reponses : {id_question: [indices]} → (score %, détail par question)."""
    questions = list(evaluation.questions.all())
    justes, detail = 0, {}
    for q in questions:
        donnees = reponses.get(str(q.pk), reponses.get(q.pk, []))
        choisies = sorted({int(i) for i in (donnees if isinstance(donnees, list) else [donnees]) if str(i).lstrip("-").isdigit()})
        correcte = choisies == sorted(int(i) for i in q.bonnes)
        justes += correcte
        detail[str(q.pk)] = {"choisies": choisies, "correcte": correcte}
    score = round(justes * 100 / len(questions)) if questions else 0
    return score, score >= seuil, detail


def verifier_certificat(inscription):
    """Toutes les ressources vues et toutes les évaluations réussies : certificat délivré (une seule fois)."""
    cours = inscription.cours
    ressources = Ressource.objects.filter(chapitre__cours=cours).count()
    if not ressources or inscription.progressions.count() < ressources:
        return None
    evaluations = set(cours.evaluations.values_list("pk", flat=True))
    if not evaluations <= evaluations_reussies(inscription):
        return None
    if hasattr(inscription, "certificat"):
        return inscription.certificat
    meilleurs = (Tentative.objects.filter(inscription=inscription).values("evaluation").annotate(m=Max("score")))
    note = round(sum(m["m"] for m in meilleurs) / len(meilleurs)) if meilleurs else None
    try:
        with transaction.atomic():
            cert = Certificat.objects.create(inscription=inscription, code=secrets.token_urlsafe(12)[:16], note=note)
    except IntegrityError:
        return Certificat.objects.get(inscription=inscription)
    Inscription.objects.filter(pk=inscription.pk).update(statut=Inscription.Statut.TERMINEE, termine_le=timezone.now())
    notifier_apres_commit({inscription.user_id}, "ACADEMY", "Certificat délivré 🎓",
                          f"Félicitations : « {cours.formation.nom} » est validé.", {"cours": cours.formation.slug})
    return cert


def marquer_terminee(inscription, ressource):
    Progression.objects.get_or_create(inscription=inscription, ressource=ressource)
    return verifier_certificat(inscription)
