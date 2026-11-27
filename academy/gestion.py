"""Alliance Academy — gestion des contenus et suivi des apprenants (espace formateur du portail et console).

Autorisé : formateurs du cours ou du parcours, responsables `formation.update` de l'assemblée du cours (national
pour un cours national). La publication reste réservée aux responsables."""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from abmci.services.acces import VueModule, nom
from mediatheque.api import id_youtube
from rbac.services import resolve_grants

from . import services
from .models import Chapitre, Cours, Evaluation, Inscription, QuestionEvaluation, Ressource


class Base(VueModule):
    flag = "academy"
    permission_apercu = "formation.view"
    message_ferme = "Alliance Academy n'est pas encore ouverte."
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def cours(self, pk):
        c = get_object_or_404(Cours.objects.select_related("formation", "eglise"), pk=pk)
        if not services.peut_gerer(self.request.user, c):
            raise PermissionDenied("Réservé aux formateurs et responsables de ce cours.")
        return c

    def responsable(self, c):
        g = resolve_grants(self.request.user)
        return g.has("formation.update", c.eglise_id) if c.eglise_id else g.is_national("formation.update")


class ChapitreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Chapitre
        fields = ["id", "ordre", "titre", "resume"]


class RessourceSerializer(serializers.ModelSerializer):
    youtube = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = Ressource
        fields = ["id", "ordre", "type", "titre", "contenu", "youtube_id", "youtube", "fichier", "duree_minutes"]
        read_only_fields = ["youtube_id"]

    def validate_fichier(self, f):
        if f and f.size > 50 * 1024 * 1024:
            raise serializers.ValidationError("Fichier limité à 50 Mo.")
        return f

    def validate(self, data):
        if "youtube" in data:
            valeur = data.pop("youtube")
            data["youtube_id"] = id_youtube(valeur)
            if valeur and not data["youtube_id"]:
                raise serializers.ValidationError({"youtube": "Adresse ou identifiant YouTube invalide."})
        type_ = data.get("type", getattr(self.instance, "type", Ressource.Type.TEXTE))
        youtube = data.get("youtube_id", getattr(self.instance, "youtube_id", ""))
        fichier = data.get("fichier", getattr(self.instance, "fichier", None))
        contenu = data.get("contenu", getattr(self.instance, "contenu", ""))
        if type_ == Ressource.Type.VIDEO and not youtube:
            raise serializers.ValidationError({"youtube": "Indiquez la vidéo YouTube."})
        if type_ in (Ressource.Type.AUDIO, Ressource.Type.PDF):
            if not fichier:
                raise serializers.ValidationError({"fichier": "Déposez le fichier."})
            ext = fichier.name.rsplit(".", 1)[-1].lower()
            if ext not in ({"pdf"} if type_ == Ressource.Type.PDF else {"mp3", "m4a", "aac", "ogg"}):
                raise serializers.ValidationError({"fichier": "Format de fichier inattendu pour ce type."})
        if type_ == Ressource.Type.TEXTE and not (contenu or "").strip():
            raise serializers.ValidationError({"contenu": "Rédigez le contenu."})
        return data


class EvaluationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evaluation
        fields = ["id", "ordre", "titre", "consigne", "tentatives_max", "chapitre"]

    def validate_chapitre(self, ch):
        cours = self.context["cours"]
        if ch and ch.cours_id != cours.pk:
            raise serializers.ValidationError("Chapitre d'un autre cours.")
        return ch


class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuestionEvaluation
        fields = ["id", "ordre", "texte", "choix", "bonnes", "explication"]

    def validate(self, data):
        choix = data.get("choix", getattr(self.instance, "choix", []))
        bonnes = data.get("bonnes", getattr(self.instance, "bonnes", []))
        if not isinstance(choix, list) or not 2 <= len(choix) <= 6 or not all(isinstance(x, str) and x.strip() for x in choix):
            raise serializers.ValidationError({"choix": "De 2 à 6 propositions non vides."})
        if not isinstance(bonnes, list) or not bonnes or not all(isinstance(i, int) and 0 <= i < len(choix) for i in bonnes):
            raise serializers.ValidationError({"bonnes": "Indiquez au moins une bonne proposition."})
        data["bonnes"] = sorted(set(bonnes))
        return data


def structure(c):
    evaluations = list(c.evaluations.prefetch_related("questions"))

    def ev(e):
        return {**EvaluationSerializer(e, context={"cours": c}).data,
                "questions": QuestionSerializer(e.questions.all(), many=True).data}
    return [{**ChapitreSerializer(ch).data,
             "ressources": [{**RessourceSerializer(r).data, "type_label": r.get_type_display()} for r in ch.ressources.all()],
             "evaluations": [ev(e) for e in evaluations if e.chapitre_id == ch.pk]}
            for ch in c.chapitres.prefetch_related("ressources")], [ev(e) for e in evaluations if e.chapitre_id is None]


class MesCoursFormateurView(Base):
    def get(self, request):
        g = resolve_grants(request.user)
        portee = g.eglises_for("formation.update") if g.has("formation.update") else frozenset()
        filtre = Q(formateurs=request.user) | Q(formation__formateur_principal=request.user)
        if portee is None:
            filtre |= Q(pk__isnull=False)
        elif portee:
            filtre |= Q(eglise_id__in=portee)
        qs = (Cours.objects.filter(filtre).distinct().select_related("formation")
              .annotate(inscrits=Count("inscriptions", filter=~Q(inscriptions__statut="abandonnee"), distinct=True),
                        certifies=Count("inscriptions__certificat", distinct=True)))
        return Response([{"id": c.pk, "slug": c.formation.slug, "titre": c.formation.nom, "publie": c.publie,
                          "inscrits": c.inscrits, "certifies": c.certifies} for c in qs.order_by("formation__nom")])


class CoursGestionView(Base):
    def get(self, request, pk):
        c = self.cours(pk)
        chapitres, finales = structure(c)
        return Response({"id": c.pk, "slug": c.formation.slug, "titre": c.formation.nom, "resume": c.resume,
                         "niveau": c.niveau, "seuil_reussite": c.seuil_reussite, "publie": c.publie,
                         "ouvert_a_tous": c.ouvert_a_tous, "chapitres": chapitres, "evaluation_finale": finales,
                         "droits": {"publier": self.responsable(c)}})

    def patch(self, request, pk):
        c = self.cours(pk)
        champs = {"resume", "niveau", "seuil_reussite", "ouvert_a_tous"}
        if self.responsable(c):
            champs.add("publie")
        elif "publie" in request.data:
            raise PermissionDenied("La publication est réservée aux responsables de la formation.")
        for k in champs & set(request.data):
            setattr(c, k, request.data[k])
        c.full_clean(exclude=["formation", "image"])
        c.save()
        return self.get(request, pk)


class ChapitresView(Base):
    def post(self, request, pk):
        c = self.cours(pk)
        ser = ChapitreSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(cours=c)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class ChapitreView(Base):
    def objet(self, pk):
        ch = get_object_or_404(Chapitre.objects.select_related("cours__formation"), pk=pk)
        self.cours(ch.cours_id)
        return ch

    def patch(self, request, pk):
        ser = ChapitreSerializer(self.objet(pk), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        self.objet(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RessourcesView(Base):
    def post(self, request, pk):
        ch = get_object_or_404(Chapitre, pk=pk)
        self.cours(ch.cours_id)
        ser = RessourceSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(chapitre=ch)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class RessourceGestionView(Base):
    def objet(self, pk):
        r = get_object_or_404(Ressource.objects.select_related("chapitre"), pk=pk)
        self.cours(r.chapitre.cours_id)
        return r

    def patch(self, request, pk):
        ser = RessourceSerializer(self.objet(pk), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        self.objet(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EvaluationsView(Base):
    def post(self, request, pk):
        c = self.cours(pk)
        ser = EvaluationSerializer(data=request.data, context={"cours": c})
        ser.is_valid(raise_exception=True)
        ser.save(cours=c)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class EvaluationGestionView(Base):
    def objet(self, pk):
        e = get_object_or_404(Evaluation, pk=pk)
        return e, self.cours(e.cours_id)

    def patch(self, request, pk):
        e, c = self.objet(pk)
        ser = EvaluationSerializer(e, data=request.data, partial=True, context={"cours": c})
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        self.objet(pk)[0].delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def post(self, request, pk):
        """Nouvelle question."""
        e, _ = self.objet(pk)
        ser = QuestionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(evaluation=e)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class QuestionGestionView(Base):
    def objet(self, pk):
        q = get_object_or_404(QuestionEvaluation.objects.select_related("evaluation"), pk=pk)
        self.cours(q.evaluation.cours_id)
        return q

    def patch(self, request, pk):
        ser = QuestionSerializer(self.objet(pk), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        self.objet(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ApprenantsView(Base):
    """Suivi : progression, meilleurs scores et certificat de chaque inscrit (données limitées au cours)."""

    def get(self, request, pk):
        c = self.cours(pk)
        evaluations = list(c.evaluations.all())
        total_r = Ressource.objects.filter(chapitre__cours=c).count()
        qs = (Inscription.objects.filter(cours=c).exclude(statut=Inscription.Statut.ABANDONNEE)
              .select_related("user", "certificat").prefetch_related("tentatives", "progressions").order_by("-created_at"))
        lignes = []
        for i in qs:
            meilleurs = {}
            for t in i.tentatives.all():
                meilleurs[t.evaluation_id] = max(meilleurs.get(t.evaluation_id, 0), t.score)
            derniere = max([p.terminee_le for p in i.progressions.all()] + [t.created_at for t in i.tentatives.all()], default=None)
            cert = getattr(i, "certificat", None)
            lignes.append({"id": i.pk, "nom": nom(i.user), "inscrit_le": i.created_at, "statut": i.get_statut_display(),
                           "progression": services.progression(i, total_r, evaluations), "derniere_activite": derniere,
                           "scores": {e.titre: meilleurs.get(e.pk) for e in evaluations},
                           "certificat": cert.code if cert else None})
        return Response({"cours": c.formation.nom, "apprenants": lignes,
                         "evaluations": [e.titre for e in evaluations],
                         "statistiques": {"inscrits": len(lignes), "certifies": sum(1 for x in lignes if x["certificat"]),
                                          "progression_moyenne": round(sum(x["progression"] for x in lignes) / len(lignes)) if lignes else 0,
                                          "score_moyen": moyenne([v for x in lignes for v in x["scores"].values() if v is not None])}})


def moyenne(valeurs):
    return round(sum(valeurs) / len(valeurs)) if valeurs else None
