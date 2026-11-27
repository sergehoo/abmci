"""Quiz bibliques (INN-23) — application (JWT) et portail (session) : quiz du jour, entraînement par niveau,
challenges et classements, corrections avec références bibliques, séries et badges. Flag « quiz »."""
import random
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response

from abmci.services.acces import VueModule, nom

from . import services
from .models import NIVEAUX, Badge, BadgeObtenu, Challenge, Participation, Question


class Base(VueModule):
    flag = "quiz"
    permission_apercu = "formation.view"
    message_ferme = "Les quiz bibliques ne sont pas encore ouverts."


class ReponsesSerializer(serializers.Serializer):
    reponses = serializers.DictField(child=serializers.IntegerField(min_value=0, max_value=5, allow_null=True))
    duree_secondes = serializers.IntegerField(min_value=0, max_value=86400, required=False, allow_null=True)


def participation_data(p, detail=None):
    return {"bonnes": p.bonnes, "total": p.total, "duree_secondes": p.duree_secondes, "le": p.created_at,
            **({"correction": detail} if detail is not None else {})}


def enregistrer(request, questions, **cible):
    ser = ReponsesSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    bonnes, detail = services.corriger(questions, ser.validated_data["reponses"])
    try:
        with transaction.atomic():
            p = Participation.objects.create(user=request.user, bonnes=bonnes, total=len(questions),
                                             duree_secondes=ser.validated_data.get("duree_secondes"),
                                             reponses={str(d["id"]): d["choisie"] for d in detail}, **cible)
    except IntegrityError:
        return Response({"detail": "Vous avez déjà répondu à ce quiz."}, status=409)
    return Response({**participation_data(p, detail), "badges": services.badges_apres(request.user, p),
                     "serie": services.serie(request.user)}, status=status.HTTP_201_CREATED)


class QuizDuJourView(Base):
    def get(self, request):
        quiz = services.quiz_du_jour()
        if not quiz:
            return Response({"disponible": False, "detail": "Le quiz du jour sera bientôt disponible."})
        questions = list(quiz.questions.all())
        p = Participation.objects.filter(user=request.user, quotidien=quiz).first()
        data = {"disponible": True, "date": quiz.date, "serie": services.serie(request.user)}
        if p:
            _, detail = services.corriger(questions, p.reponses)
            data["participation"] = participation_data(p, detail)
        else:
            data["questions"] = [services.question_publique(q) for q in questions]
        return Response(data)

    def post(self, request):
        quiz = services.quiz_du_jour()
        if not quiz:
            return Response({"detail": "Aucun quiz aujourd'hui."}, status=404)
        return enregistrer(request, list(quiz.questions.all()), quotidien=quiz)


class EntrainementView(Base):
    """Questions validées au hasard (niveau, thème) ; correction immédiate, sans classement."""

    def get(self, request):
        qs = services.validees()
        niveau = request.query_params.get("niveau")
        if niveau in dict(NIVEAUX):
            qs = qs.filter(niveau=niveau)
        if request.query_params.get("theme"):
            qs = qs.filter(theme__iexact=request.query_params["theme"][:60])
        ids = list(qs.values_list("pk", flat=True))
        choisies = Question.objects.filter(pk__in=random.sample(ids, min(5, len(ids))))
        themes = sorted(set(services.validees().exclude(theme="").values_list("theme", flat=True)))
        return Response({"questions": [services.question_publique(q) for q in choisies], "themes": themes,
                         "niveaux": [{"code": c, "label": lbl} for c, lbl in NIVEAUX]})

    def post(self, request):
        ser = ReponsesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ids = [int(k) for k in ser.validated_data["reponses"] if str(k).isdigit()][:20]
        questions = list(services.validees().filter(pk__in=ids))
        bonnes, detail = services.corriger(questions, ser.validated_data["reponses"])
        return Response({"bonnes": bonnes, "total": len(questions), "correction": detail})


def challenges_visibles(user):
    fidele = getattr(user, "fidele", None)
    eglise = getattr(fidele, "eglise_id", None)
    return Challenge.objects.filter(publie=True).filter(Q(eglise__isnull=True) | Q(eglise_id=eglise)).select_related("eglise")


def challenge_data(c, user, detail=False):
    maintenant = timezone.now()
    p = c.participations.filter(user=user).first()
    data = {"id": c.pk, "titre": c.titre, "description": c.description, "niveau": dict(NIVEAUX)[c.niveau], "debut": c.debut,
            "fin": c.fin, "en_cours": c.debut <= maintenant <= c.fin, "termine": c.fin < maintenant,
            "eglise": c.eglise.name if c.eglise_id else None, "participants": c.participations.count(),
            "ma_participation": participation_data(p) if p else None}
    if detail:
        data["classement"] = [{"rang": i + 1, "nom": nom(x.user), "bonnes": x.bonnes, "total": x.total,
                               "duree_secondes": x.duree_secondes, "moi": x.user_id == user.pk}
                              for i, x in enumerate(services.classement(c))]
        if data["en_cours"] and not p:
            data["questions"] = [services.question_publique(q) for q in c.questions.all()]
    return data


class ChallengesView(Base):
    def get(self, request):
        qs = challenges_visibles(request.user).filter(fin__gte=timezone.now() - timedelta(days=30))
        return Response([challenge_data(c, request.user) for c in qs.order_by("-debut")[:30]])


class ChallengeView(Base):
    def get(self, request, pk):
        return Response(challenge_data(get_object_or_404(challenges_visibles(request.user), pk=pk), request.user, detail=True))

    def post(self, request, pk):
        c = get_object_or_404(challenges_visibles(request.user), pk=pk)
        if not c.debut <= timezone.now() <= c.fin:
            return Response({"detail": "Ce challenge n'est pas ouvert."}, status=400)
        return enregistrer(request, list(c.questions.all()), challenge=c)


class MoiView(Base):
    """Statistiques personnelles, série, badges (obtenus ou à gagner) et derniers quiz."""

    def get(self, request):
        ps = Participation.objects.filter(user=request.user)
        totaux = ps.aggregate(b=Sum("bonnes"), t=Sum("total"))
        obtenus = {b.badge_id: b.obtenu_le for b in BadgeObtenu.objects.filter(user=request.user)}
        return Response({
            "quiz": ps.count(), "bonnes": totaux["b"] or 0, "questions": totaux["t"] or 0,
            "reussite": round((totaux["b"] or 0) * 100 / totaux["t"]) if totaux["t"] else 0,
            "serie": services.serie(request.user),
            "badges": [{"code": b.code, "nom": b.nom, "description": b.description, "icone": b.icone,
                        "obtenu_le": obtenus.get(b.pk)} for b in Badge.objects.all()],
            "historique": [{"type": "challenge" if p.challenge_id else "jour", "titre": p.challenge.titre if p.challenge_id
                            else f"Quiz du {p.quotidien.date:%d/%m/%Y}", **participation_data(p)}
                           for p in ps.select_related("challenge", "quotidien").order_by("-created_at")[:15]],
        })
