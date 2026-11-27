"""Formation → Quiz bibliques (`formation.*`) : banque de questions (rédaction `formation.update`, validation
`formation.manage`), challenges (assemblée ou national), statistiques."""
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import nom
from fidele.models import Eglise
from quiz.livres import LIVRES
from quiz.models import NIVEAUX, Challenge, Participation, Question

from .listes import ConsolePagination, tracer
from .views import ConsoleAPIView


def _peut(g, action, eglise_id):
    return g.has(f"formation.{action}", eglise_id) if eglise_id else g.is_national(f"formation.{action}")


class Base(ConsoleAPIView):
    required_permission = "formation.view"


class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = ["texte", "choix", "bonne_reponse", "explication", "livre", "chapitre", "verset_debut", "verset_fin", "niveau", "theme"]

    def validate(self, data):
        choix = data.get("choix", getattr(self.instance, "choix", []))
        if not isinstance(choix, list) or not 2 <= len(choix) <= 4 or not all(isinstance(c, str) and c.strip() for c in choix):
            raise serializers.ValidationError({"choix": "De 2 à 4 propositions non vides."})
        if not 0 <= data.get("bonne_reponse", getattr(self.instance, "bonne_reponse", 0)) < len(choix):
            raise serializers.ValidationError({"bonne_reponse": "Indiquez la bonne proposition."})
        debut = data.get("verset_debut", getattr(self.instance, "verset_debut", None))
        fin = data.get("verset_fin", getattr(self.instance, "verset_fin", None))
        if fin and (not debut or fin < debut):
            raise serializers.ValidationError({"verset_fin": "Plage de versets incohérente."})
        return data


def _question(q, stats=None):
    s = (stats or {}).get(q.pk)
    return {"id": q.pk, "texte": q.texte, "choix": q.choix, "bonne_reponse": q.bonne_reponse, "explication": q.explication,
            "livre": q.livre, "chapitre": q.chapitre, "verset_debut": q.verset_debut, "verset_fin": q.verset_fin,
            "reference": q.reference, "niveau": q.niveau, "niveau_label": q.get_niveau_display(), "theme": q.theme,
            "statut": q.statut, "statut_label": q.get_statut_display(), "auteur": nom(q.auteur), "valide_par": nom(q.valide_par),
            "valide_le": q.valide_le, "derniere_utilisation": q.derniere_utilisation, "reussite": s}


class QuestionsView(Base):
    def get(self, request):
        p = request.query_params
        qs = Question.objects.select_related("auteur", "valide_par")
        if p.get("statut") in Question.Statut.values:
            qs = qs.filter(statut=p["statut"])
        if p.get("niveau") in dict(NIVEAUX):
            qs = qs.filter(niveau=p["niveau"])
        if p.get("q"):
            q = p["q"].strip()[:80]
            qs = qs.filter(Q(texte__icontains=q) | Q(theme__icontains=q) | Q(livre__icontains=q))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs.order_by("-created_at"), request, view=self)
        resp = pagination.get_paginated_response([_question(q) for q in page])
        resp.data["compteurs"] = dict(Question.objects.values_list("statut").annotate(n=Count("id")))
        resp.data["livres"] = LIVRES
        resp.data["niveaux"] = [{"code": c, "label": lbl} for c, lbl in NIVEAUX]
        resp.data["droits"] = {"update": request.grants.has("formation.update"), "manage": request.grants.has("formation.manage")}
        return resp

    def post(self, request):
        if not request.grants.has("formation.update"):
            raise PermissionDenied("Rédaction réservée à l'équipe formation.")
        ser = QuestionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        q = ser.save(auteur=request.user)
        tracer(request, "creation_question_quiz", q)
        return Response(_question(q), status=status.HTTP_201_CREATED)


class QuestionView(Base):
    def patch(self, request, pk):
        q = get_object_or_404(Question, pk=pk)
        if not request.grants.has("formation.update"):
            raise PermissionDenied("Rédaction réservée à l'équipe formation.")
        ser = QuestionSerializer(q, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save(statut=Question.Statut.PROPOSEE, valide_par=None, valide_le=None)  # toute modification repasse en validation
        tracer(request, "modification_question_quiz", q)
        return Response(_question(q))

    def post(self, request, pk):
        """Validation (relecture théologique) ou retrait."""
        if not request.grants.has("formation.manage"):
            raise PermissionDenied("Validation réservée aux responsables (formation.manage).")
        q = get_object_or_404(Question, pk=pk)
        action = request.data.get("action")
        if action == "valider":
            q.statut, q.valide_par, q.valide_le = Question.Statut.VALIDEE, request.user, timezone.now()
        elif action == "retirer":
            q.statut = Question.Statut.RETIREE
        else:
            return Response({"action": ["valider ou retirer."]}, status=400)
        q.save()
        tracer(request, f"question_quiz_{action}", q)
        return Response(_question(q))


class ChallengeSerializer(serializers.ModelSerializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), allow_null=True, required=False)
    questions = serializers.PrimaryKeyRelatedField(queryset=Question.objects.filter(statut="validee"), many=True)

    class Meta:
        model = Challenge
        fields = ["titre", "description", "niveau", "debut", "fin", "questions", "eglise", "publie"]

    def validate(self, data):
        debut = data.get("debut", getattr(self.instance, "debut", None))
        fin = data.get("fin", getattr(self.instance, "fin", None))
        if debut and fin and fin <= debut:
            raise serializers.ValidationError({"fin": "La fin doit suivre le début."})
        if "questions" in data and not 3 <= len(data["questions"]) <= 20:
            raise serializers.ValidationError({"questions": "De 3 à 20 questions validées."})
        return data


def _challenge(request, c):
    return {"id": c.pk, "titre": c.titre, "description": c.description, "niveau": c.niveau, "debut": c.debut, "fin": c.fin,
            "publie": c.publie, "eglise": {"id": c.eglise_id, "name": c.eglise.name} if c.eglise_id else None,
            "questions": list(c.questions.values_list("pk", flat=True)), "participants": c.participations.count(),
            "droits": {"update": _peut(request.grants, "update", c.eglise_id)}}


class ChallengesView(Base):
    def challenges(self):
        scope = self.request.grants.eglises_for("formation.view")
        qs = Challenge.objects.select_related("eglise")
        return qs if scope is None else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope))

    def get(self, request):
        return Response([_challenge(request, c) for c in self.challenges()[:100]])

    def post(self, request):
        ser = ChallengeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        if not _peut(request.grants, "create", eglise.pk if eglise else None):
            raise PermissionDenied("Challenge de cette assemblée (national : responsables nationaux).")
        c = ser.save(cree_par=request.user)
        tracer(request, "creation_challenge", c)
        return Response(_challenge(request, c), status=status.HTTP_201_CREATED)


class ChallengeView(ChallengesView):
    http_method_names = ["patch", "options"]  # pas de GET de détail (évite l'appel du GET de liste avec pk)

    def patch(self, request, pk):
        c = get_object_or_404(self.challenges(), pk=pk)
        if not _peut(request.grants, "update", c.eglise_id):
            raise PermissionDenied("Action non autorisée pour ce challenge.")
        ser = ChallengeSerializer(c, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(_challenge(request, c))


class StatistiquesView(Base):
    """Participation des 30 derniers jours, taux de réussite et questions les plus difficiles."""

    def get(self, request):
        depuis = timezone.now() - timedelta(days=30)
        ps = Participation.objects.filter(created_at__gte=depuis)
        par_jour = (ps.annotate(jour=TruncDate("created_at")).values("jour").annotate(n=Count("id"), joueurs=Count("user", distinct=True))
                    .order_by("jour"))
        totaux = ps.aggregate(b=Sum("bonnes"), t=Sum("total"))
        compte = {}
        for p in ps.only("reponses", "quotidien_id", "challenge_id"):
            for qid, choisie in (p.reponses or {}).items():
                compte.setdefault(int(qid), []).append(choisie)
        questions = {q.pk: q for q in Question.objects.filter(pk__in=compte)}
        difficiles = sorted(((sum(1 for c in v if c == questions[k].bonne_reponse) * 100 // len(v), k) for k, v in compte.items()
                             if k in questions and len(v) >= 3))[:5]
        return Response({
            "par_jour": [{"jour": r["jour"], "participations": r["n"], "joueurs": r["joueurs"]} for r in par_jour],
            "participations": ps.count(), "joueurs": ps.values("user").distinct().count(),
            "reussite": round((totaux["b"] or 0) * 100 / totaux["t"]) if totaux["t"] else 0,
            "difficiles": [{"reussite": r, **_question(questions[k])} for r, k in difficiles],
            "banque": dict(Question.objects.values_list("statut").annotate(n=Count("id"))),
        })
