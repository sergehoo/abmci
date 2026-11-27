"""Alliance Kids (INN-24) — espace parent (application et portail, compte du parent) : profils enfants
supervisés, contrôle parental, contenus validés par âge, jeux éducatifs, journal d'activité. Flag « kids ».

Les profils enfants ne sont jamais exposés hors du compte du parent : aucune recherche, aucun profil public,
aucune interaction entre utilisateurs."""
import random
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from abmci.services.acces import VueModule
from quiz import services as quiz

from .models import AVATARS, TRANCHES, TYPES, Activite, Contenu, Enfant, EspaceParent

MAX_ENFANTS = 6
ESSAIS_CODE = 5


class Base(VueModule):
    flag = "kids"
    permission_apercu = "formation.view"
    message_ferme = "Alliance Kids n'est pas encore ouvert."

    def enfant(self, pk):
        return get_object_or_404(Enfant, pk=pk, parent=self.request.user)


def espace(user):
    return EspaceParent.objects.get_or_create(parent=user)[0]


def verifier_code(user, code):
    """Code parent requis s'il est défini ; blocage 15 minutes après 5 essais erronés."""
    e = espace(user)
    if not e.code_hash:
        return True
    if e.bloque_jusqu_a and e.bloque_jusqu_a > timezone.now():
        raise PermissionDenied("Trop d'essais : réessayez dans quelques minutes.")
    if code and check_password(str(code), e.code_hash):
        if e.echecs:
            EspaceParent.objects.filter(pk=e.pk).update(echecs=0, bloque_jusqu_a=None)
        return True
    e.echecs += 1
    if e.echecs >= ESSAIS_CODE:
        e.echecs, e.bloque_jusqu_a = 0, timezone.now() + timedelta(minutes=15)
    e.save(update_fields=["echecs", "bloque_jusqu_a"])
    return False


def exiger_code(request):
    if not verifier_code(request.user, request.data.get("code_parent")):
        raise PermissionDenied("Code parent incorrect.")


def minutes_aujourdhui(enfant):
    debut = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    total = Activite.objects.filter(enfant=enfant, created_at__gte=debut).aggregate(t=Sum("duree_secondes"))["t"] or 0
    return total // 60


def acces(enfant):
    """(autorisé, raison) : plage horaire et temps quotidien du contrôle parental."""
    maintenant = timezone.localtime().time()
    if enfant.heure_debut and enfant.heure_fin and not (enfant.heure_debut <= maintenant <= enfant.heure_fin):
        return False, f"Alliance Kids est disponible de {enfant.heure_debut:%H:%M} à {enfant.heure_fin:%H:%M}."
    if minutes_aujourdhui(enfant) >= enfant.minutes_par_jour:
        return False, "Le temps prévu pour aujourd'hui est écoulé. À demain !"
    return True, ""


def enfant_data(e):
    ok, raison = acces(e)
    return {"id": e.pk, "prenom": e.prenom, "annee_naissance": e.annee_naissance, "avatar": e.avatar, "tranche": e.tranche,
            "minutes_par_jour": e.minutes_par_jour, "heure_debut": e.heure_debut, "heure_fin": e.heure_fin,
            "types_autorises": e.types_autorises, "minutes_aujourdhui": minutes_aujourdhui(e), "acces": ok, "raison": raison}


class EnfantSerializer(serializers.ModelSerializer):
    types_autorises = serializers.ListField(child=serializers.ChoiceField(choices=[t for t, _ in TYPES]), required=False, max_length=4)

    class Meta:
        model = Enfant
        fields = ["prenom", "annee_naissance", "avatar", "minutes_par_jour", "heure_debut", "heure_fin", "types_autorises"]

    def validate_annee_naissance(self, a):
        age = timezone.localdate().year - a
        if not 3 <= age <= 12:
            raise serializers.ValidationError("Alliance Kids s'adresse aux enfants de 3 à 12 ans.")
        return a

    def validate(self, data):
        debut = data.get("heure_debut", getattr(self.instance, "heure_debut", None))
        fin = data.get("heure_fin", getattr(self.instance, "heure_fin", None))
        if (debut is None) != (fin is None) or (debut and fin and fin <= debut):
            raise serializers.ValidationError({"heure_fin": "Indiquez une plage horaire cohérente (début et fin)."})
        return data


class ParentView(Base):
    """Espace parent : enfants, code parent défini ou non, contenus disponibles par type."""

    def get(self, request):
        return Response({"code_defini": bool(espace(request.user).code_hash),
                         "enfants": [enfant_data(e) for e in Enfant.objects.filter(parent=request.user)],
                         "avatars": AVATARS, "types": [{"code": c, "label": lbl} for c, lbl in TYPES],
                         "tranches": [{"code": c, "label": lbl} for c, lbl in TRANCHES]})


class CodeParentView(Base):
    def put(self, request):
        """Définition ou changement du code parent (4 à 6 chiffres ; l'ancien est exigé pour le changer)."""
        code = str(request.data.get("code") or "")
        if not (code.isdigit() and 4 <= len(code) <= 6):
            return Response({"code": ["4 à 6 chiffres."]}, status=400)
        e = espace(request.user)
        if e.code_hash and not verifier_code(request.user, request.data.get("ancien")):
            raise PermissionDenied("Ancien code incorrect.")
        e.code_hash = make_password(code)
        e.save(update_fields=["code_hash"])
        return Response({"code_defini": True})

    def post(self, request):
        """Vérification (sortie du mode enfant)."""
        return Response({"valide": verifier_code(request.user, request.data.get("code"))})


class EnfantsView(Base):
    def post(self, request):
        exiger_code(request)
        if Enfant.objects.filter(parent=request.user).count() >= MAX_ENFANTS:
            return Response({"detail": f"{MAX_ENFANTS} profils enfants au maximum."}, status=400)
        ser = EnfantSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        e = ser.save(parent=request.user)
        return Response(enfant_data(e), status=status.HTTP_201_CREATED)


class EnfantView(Base):
    def patch(self, request, pk):
        exiger_code(request)
        ser = EnfantSerializer(self.enfant(pk), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        return Response(enfant_data(ser.save()))

    def delete(self, request, pk):
        exiger_code(request)
        self.enfant(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def contenus_pour(enfant):
    qs = Contenu.objects.filter(statut=Contenu.Statut.VALIDE)
    contenus = [c for c in qs.order_by("-valide_le") if not c.tranches or enfant.tranche in c.tranches]
    if enfant.types_autorises:
        contenus = [c for c in contenus if c.type in enfant.types_autorises]
    return contenus


def url(request, f):
    try:
        return request.build_absolute_uri(f.url) if f else None
    except ValueError:
        return None


def contenu_data(request, c, detail=False):
    data = {"id": c.pk, "titre": c.titre, "type": c.type, "type_label": c.get_type_display(), "resume": c.resume,
            "image": url(request, c.image), "duree_minutes": c.duree_minutes, "jeu": c.jeu, "reference": c.reference}
    if detail:
        data.update({"texte": c.texte if c.jeu != Contenu.Jeu.VERSET else "", "youtube_id": c.youtube_id,
                     "audio": url(request, c.fichier)})
        if c.jeu == Contenu.Jeu.VERSET:
            mots = c.texte.split()
            melange = mots[:]
            while len(mots) > 1 and melange == mots:
                random.shuffle(melange)
            data["mots"] = melange
    return data


class ContenusEnfantView(Base):
    """Mode enfant : contenus autorisés pour cet enfant (âge, types), si la plage et le temps le permettent."""

    def get(self, request, pk):
        e = self.enfant(pk)
        ok, raison = acces(e)
        if not ok:
            return Response({"acces": False, "raison": raison, "enfant": enfant_data(e), "contenus": []})
        contenus = contenus_pour(e)
        if request.query_params.get("type") in dict(TYPES):
            contenus = [c for c in contenus if c.type == request.query_params["type"]]
        return Response({"acces": True, "enfant": enfant_data(e), "contenus": [contenu_data(request, c) for c in contenus[:100]]})


class ContenuEnfantView(Base):
    def get(self, request, pk, contenu):
        e = self.enfant(pk)
        ok, raison = acces(e)
        if not ok:
            raise PermissionDenied(raison)
        c = next((x for x in contenus_pour(e) if x.pk == contenu), None)
        if c is None:
            return Response({"detail": "Contenu indisponible."}, status=404)
        data = contenu_data(request, c, detail=True)
        if c.jeu == Contenu.Jeu.QUIZ:
            ids = list(quiz.validees().filter(niveau="enfant").values_list("pk", flat=True))
            data["questions"] = [quiz.question_publique(q) for q in quiz.validees().filter(pk__in=random.sample(ids, min(5, len(ids))))]
        return Response(data)


class ActiviteSerializer(serializers.Serializer):
    contenu = serializers.IntegerField()
    duree_secondes = serializers.IntegerField(min_value=0, max_value=4 * 3600)
    reponses = serializers.DictField(child=serializers.IntegerField(allow_null=True), required=False)
    ordre = serializers.ListField(child=serializers.CharField(max_length=60), required=False, max_length=80)


class ActiviteView(Base):
    """Fin d'une activité : temps comptabilisé (contrôle parental) ; correction du jeu le cas échéant."""

    def post(self, request, pk):
        e = self.enfant(pk)
        ser = ActiviteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        c = next((x for x in contenus_pour(e) if x.pk == v["contenu"]), None)
        if c is None:
            return Response({"detail": "Contenu indisponible."}, status=404)
        resultat, score = {}, ""
        if c.jeu == Contenu.Jeu.QUIZ and v.get("reponses"):
            ids = [int(k) for k in v["reponses"] if str(k).isdigit()][:10]
            bonnes, detail = quiz.corriger(list(quiz.validees().filter(pk__in=ids, niveau="enfant")), v["reponses"])
            resultat, score = {"bonnes": bonnes, "total": len(detail), "correction": detail}, f"{bonnes}/{len(detail)}"
        elif c.jeu == Contenu.Jeu.VERSET and "ordre" in v:
            juste = v["ordre"] == c.texte.split()
            resultat, score = {"juste": juste, "verset": c.texte, "reference": c.reference}, "juste" if juste else "à revoir"
        Activite.objects.create(enfant=e, contenu=c, type=c.type, duree_secondes=v["duree_secondes"], score=score)
        return Response({**resultat, "enfant": enfant_data(e)}, status=status.HTTP_201_CREATED)


class JournalView(Base):
    """Journal pour le parent : 14 derniers jours (minutes par jour) et dernières activités."""

    def get(self, request, pk):
        e = self.enfant(pk)
        depuis = timezone.now() - timedelta(days=14)
        activites = list(Activite.objects.filter(enfant=e, created_at__gte=depuis).select_related("contenu"))
        par_jour = {}
        for a in activites:
            jour = timezone.localtime(a.created_at).date().isoformat()
            par_jour[jour] = par_jour.get(jour, 0) + a.duree_secondes
        return Response({"enfant": enfant_data(e),
                         "par_jour": [{"jour": j, "minutes": s // 60} for j, s in sorted(par_jour.items())],
                         "activites": [{"le": a.created_at, "type": a.get_type_display(), "titre": a.contenu.titre if a.contenu else "—",
                                        "minutes": a.duree_secondes // 60, "score": a.score} for a in activites[:50]]})
