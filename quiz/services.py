"""Quiz bibliques — tirage du quiz du jour, correction (avec le texte biblique disponible), séries et badges."""
import random
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from fidele.models import BibleVerse

from .models import Badge, BadgeObtenu, Participation, Question, QuizQuotidien

NB_QUESTIONS_JOUR = 5


def validees():
    return Question.objects.filter(statut=Question.Statut.VALIDEE)


def quiz_du_jour(jour=None):
    """Quiz du jour, tiré une fois (questions validées les moins récemment utilisées, hors niveau enfant)."""
    jour = jour or timezone.localdate()
    quiz = QuizQuotidien.objects.filter(date=jour).first()
    if quiz:
        return quiz
    candidates = list(validees().exclude(niveau="enfant").order_by("derniere_utilisation", "?")
                      .values_list("pk", flat=True)[:NB_QUESTIONS_JOUR * 3])
    if len(candidates) < NB_QUESTIONS_JOUR:
        return None
    choisies = random.sample(candidates, NB_QUESTIONS_JOUR)
    try:
        with transaction.atomic():
            quiz = QuizQuotidien.objects.create(date=jour)
            quiz.questions.set(choisies)
            Question.objects.filter(pk__in=choisies).update(derniere_utilisation=jour)
    except IntegrityError:  # tirage concurrent
        quiz = QuizQuotidien.objects.get(date=jour)
    return quiz


def texte_biblique(q, version="LSG"):
    if not q.verset_debut:
        return None
    fin = q.verset_fin or q.verset_debut
    versets = BibleVerse.objects.filter(book__iexact=q.livre, chapter=q.chapitre, verse__gte=q.verset_debut, verse__lte=fin)
    choix = versets.filter(version__code=version) or versets
    textes = [v.text for v in choix.order_by("verse")[:6]]
    return " ".join(textes) or None


def question_publique(q):
    return {"id": q.pk, "texte": q.texte, "choix": q.choix, "niveau": q.niveau, "theme": q.theme}


def corriger(questions, reponses):
    """reponses : {id: indice}. Renvoie (bonnes, détail public avec référence et texte biblique)."""
    bonnes, detail = 0, []
    for q in questions:
        valeur = reponses.get(str(q.pk), reponses.get(q.pk))
        try:
            choisie = int(valeur) if valeur is not None else None
        except (TypeError, ValueError):
            choisie = None
        correcte = choisie == q.bonne_reponse
        bonnes += correcte
        detail.append({"id": q.pk, "texte": q.texte, "choix": q.choix, "choisie": choisie, "bonne_reponse": q.bonne_reponse,
                       "correcte": correcte, "explication": q.explication, "reference": q.reference,
                       "verset": texte_biblique(q)})
    return bonnes, detail


def serie(user, jour=None):
    """Nombre de jours consécutifs (jusqu'à aujourd'hui ou hier) avec un quiz du jour terminé."""
    jour = jour or timezone.localdate()
    dates = set(Participation.objects.filter(user=user, quotidien__isnull=False, quotidien__date__gte=jour - timedelta(days=400))
                .values_list("quotidien__date", flat=True))
    courant = jour if jour in dates else jour - timedelta(days=1)
    n = 0
    while courant in dates:
        n += 1
        courant -= timedelta(days=1)
    return n


def attribuer(user, code):
    badge = Badge.objects.filter(code=code).first()
    if badge and not BadgeObtenu.objects.filter(user=user, badge=badge).exists():
        try:
            with transaction.atomic():
                BadgeObtenu.objects.create(user=user, badge=badge)
            return {"code": badge.code, "nom": badge.nom, "description": badge.description, "icone": badge.icone}
        except IntegrityError:
            return None
    return None


def badges_apres(user, participation):
    nouveaux = [attribuer(user, "premier-pas")]
    if participation.total and participation.bonnes == participation.total:
        nouveaux.append(attribuer(user, "sans-faute"))
    if participation.challenge_id:
        nouveaux.append(attribuer(user, "challenger"))
    if participation.quotidien_id:
        s = serie(user)
        if s >= 7:
            nouveaux.append(attribuer(user, "serie-7"))
        if s >= 30:
            nouveaux.append(attribuer(user, "serie-30"))
    if (Participation.objects.filter(user=user).aggregate(t=Sum("bonnes"))["t"] or 0) >= 100:
        nouveaux.append(attribuer(user, "cent-bonnes"))
    return [b for b in nouveaux if b]


def classement(challenge, limite=10):
    return list(challenge.participations.select_related("user").order_by("-bonnes", "duree_secondes", "created_at")[:limite])


def podiums_de_la_veille():
    """Tâche quotidienne : badge « Podium » aux trois premiers des challenges terminés la veille."""
    from .models import Challenge
    hier = timezone.now() - timedelta(days=1)
    n = 0
    for ch in Challenge.objects.filter(publie=True, fin__gte=hier, fin__lt=timezone.now()):
        for p in classement(ch, 3):
            n += bool(attribuer(p.user, "podium"))
    return n
