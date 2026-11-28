"""Administration « Connais ton Église » (INN-31, module Communication, portée nationale).

- communication.view    consulter les contenus, l'historique, l'aperçu
- communication.create  créer ; communication.update : modifier, réordonner, soumettre à validation
- communication.delete  supprimer
- communication.manage  valider (publier), renvoyer en rédaction, archiver — jamais sa propre soumission
Chaque action est historisée (modèle) et tracée (journal d'audit)."""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from abmci.services.acces import nom
from connais_eglise import balisage
from connais_eglise.api import contenu_public, module_actif
from connais_eglise.images import preparer_image
from connais_eglise.models import MODELES, Article, Media, Rubrique, Statut

from .listes import tracer
from .views import ConsoleAPIView

CHAMPS_COMMUNS = ["id", "ordre", "statut", "statut_label", "modifie_depuis_publication", "publie_le", "soumis_par",
                  "soumis_le", "valide_par", "valide_le", "commentaire_validation", "source_url", "created_at",
                  "updated_at"]
LECTURE_SEULE = [c for c in CHAMPS_COMMUNS if c not in ("ordre", "source_url")]
CHAMPS_EDITABLES = {
    "rubriques": ["code", "titre", "sous_titre", "icone", "image", "introduction", "module_lie", "lien_externe",
                  "libelle_lien"],
    "articles": ["rubrique", "titre", "slug", "resume", "contenu", "image", "video_url"],
    "dirigeants": ["nom", "fonction", "resume", "biographie", "photo"],
    "ministeres": ["nom", "slug", "accroche", "description", "image"],
    "medias": ["rubrique", "type", "titre", "legende", "credit", "image", "video_url"],
}
CHAMPS_IMAGE = {"image", "photo"}


def serialiseur(type_):
    modele = MODELES[type_]

    class S(serializers.ModelSerializer):
        statut_label = serializers.CharField(source="get_statut_display", read_only=True)
        modifie_depuis_publication = serializers.BooleanField(read_only=True)
        soumis_par = serializers.SerializerMethodField()
        valide_par = serializers.SerializerMethodField()

        class Meta:
            model = modele
            fields = CHAMPS_COMMUNS + CHAMPS_EDITABLES[type_]
            read_only_fields = LECTURE_SEULE

        def get_soumis_par(self, obj):
            return nom(obj.soumis_par)

        def get_valide_par(self, obj):
            return nom(obj.valide_par)

        def validate(self, attrs):
            for champ in CHAMPS_IMAGE & set(attrs):
                if attrs[champ]:
                    attrs[champ] = preparer_image(attrs[champ])
            instance = self.instance or modele()
            for k, v in attrs.items():
                setattr(instance, k, v)
            try:
                instance.clean()
            except DjangoValidationError as e:
                raise serializers.ValidationError(e.message_dict if hasattr(e, "message_dict") else e.messages)
            if "lien_externe" in attrs and attrs["lien_externe"] and not balisage.lien_autorise(attrs["lien_externe"]):
                raise serializers.ValidationError({"lien_externe": "Domaine non autorisé."})
            return attrs

    S.__name__ = f"{modele.__name__}ConsoleSerializer"
    return S


SERIALISEURS = {t: serialiseur(t) for t in MODELES}


class EgliseBase(ConsoleAPIView):
    required_permission = "communication.view"
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def exiger(self, action):
        if not self.request.grants.is_national(f"communication.{action}"):
            raise PermissionDenied("« Connais ton Église » relève de la communication nationale.")

    def type_ou_404(self, type_):
        if type_ not in MODELES:
            from django.http import Http404
            raise Http404
        return MODELES[type_]

    def donnees(self, type_, obj):
        d = SERIALISEURS[type_](obj, context={"request": self.request}).data
        for champ in CHAMPS_IMAGE & set(d):
            fichier = getattr(obj, champ)
            d[champ] = self.request.build_absolute_uri(fichier.url) if fichier else None
        return d


class AccueilView(EgliseBase):
    def get(self, request):
        g = request.grants
        rubriques = []
        for r in Rubrique.objects.order_by("ordre", "pk"):
            rubriques.append({**self.donnees("rubriques", r),
                              "nb_articles": r.articles.count(),
                              "nb_en_validation": r.articles.filter(statut=Statut.EN_VALIDATION).count()})
        a_valider = sum(m.objects.filter(statut=Statut.EN_VALIDATION).count() for m in MODELES.values())
        return Response({
            "rubriques": rubriques, "a_valider": a_valider, "module_actif": module_actif(),
            "droits": {a: g.is_national(f"communication.{a}") for a in ("create", "update", "delete", "manage")},
            "statuts": [{"value": v, "label": l} for v, l in Statut.choices],
            "modules": [{"value": v, "label": l} for v, l in Rubrique._meta.get_field("module_lie").choices],
            "domaines_autorises": list(balisage.domaines()),
        })


class ListeView(EgliseBase):
    def get(self, request, type_):
        modele = self.type_ou_404(type_)
        qs = modele.objects.order_by("ordre", "pk")
        if "rubrique" in request.query_params and modele in (Article, Media):
            qs = qs.filter(rubrique_id=request.query_params["rubrique"])
        if request.query_params.get("statut"):
            qs = qs.filter(statut=request.query_params["statut"])
        return Response([self.donnees(type_, o) for o in qs])

    def post(self, request, type_):
        modele = self.type_ou_404(type_)
        self.exiger("create")
        ser = SERIALISEURS[type_](data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        if "ordre" not in request.data:
            dernier = modele.objects.order_by("-ordre").values_list("ordre", flat=True).first()
            ser.validated_data["ordre"] = (dernier or 0) + 1
        obj = ser.save(statut=Statut.BROUILLON)
        tracer(request, f"creation_{type_}_eglise", obj)
        return Response(self.donnees(type_, obj), status=status.HTTP_201_CREATED)


class DetailView(EgliseBase):
    def get(self, request, type_, pk):
        obj = get_object_or_404(self.type_ou_404(type_), pk=pk)
        return Response({**self.donnees(type_, obj), "version_publiee": obj.version_publiee})

    def patch(self, request, type_, pk):
        obj = get_object_or_404(self.type_ou_404(type_), pk=pk)
        self.exiger("update")
        ser = SERIALISEURS[type_](obj, data=request.data, partial=True, context={"request": request})
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            obj = ser.save()
            obj.marquer_modifie()
            obj.save()
        tracer(request, f"modification_{type_}_eglise", obj, champs=sorted(ser.validated_data))
        return Response(self.donnees(type_, obj))

    def delete(self, request, type_, pk):
        obj = get_object_or_404(self.type_ou_404(type_), pk=pk)
        self.exiger("delete")
        tracer(request, f"suppression_{type_}_eglise", obj)
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActionView(EgliseBase):
    ACTIONS = {"soumettre": "update", "publier": "manage", "renvoyer": "manage", "archiver": "manage"}

    def post(self, request, type_, pk, action):
        obj = get_object_or_404(self.type_ou_404(type_), pk=pk)
        if action not in self.ACTIONS:
            raise ValidationError({"action": "Action inconnue."})
        self.exiger(self.ACTIONS[action])
        if action == "publier" and isinstance(obj, (Article, Media)) and obj.rubrique_id:
            # Un article ne peut pas être publié dans une rubrique jamais publiée (il resterait invisible)
            if not Rubrique.objects.filter(pk=obj.rubrique_id).exclude(version_publiee=None).exists():
                raise ValidationError({"detail": "Publiez d'abord la rubrique de ce contenu."})
        try:
            with transaction.atomic():
                if action == "renvoyer":
                    obj.renvoyer(request.user, request.data.get("commentaire", ""))
                else:
                    getattr(obj, action)(request.user)
        except DjangoValidationError as e:
            raise ValidationError({"detail": " ".join(e.messages)})
        tracer(request, f"{action}_{type_}_eglise", obj)
        return Response(self.donnees(type_, obj))


class OrdreView(EgliseBase):
    """Réorganisation (glisser-déposer) : appliquée immédiatement, y compris à l'affichage public."""

    def post(self, request, type_):
        modele = self.type_ou_404(type_)
        self.exiger("update")
        ids = request.data.get("ids")
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            raise ValidationError({"ids": "Liste d'identifiants attendue."})
        objets = {o.pk: o for o in modele.objects.filter(pk__in=ids)}
        if len(objets) != len(set(ids)):
            raise ValidationError({"ids": "Identifiants inconnus."})
        with transaction.atomic():
            for rang, pk in enumerate(ids, start=1):
                if objets[pk].ordre != rang:
                    objets[pk].ordre = rang
                    objets[pk].save(update_fields=["ordre", "updated_at"])
        tracer(request, f"reorganisation_{type_}_eglise", None, ids=ids)
        return Response({"ok": True})


class HistoriqueView(EgliseBase):
    TYPES = {"+": "Création", "~": "Modification", "-": "Suppression"}

    def get(self, request, type_, pk):
        modele = self.type_ou_404(type_)
        obj = get_object_or_404(modele, pk=pk)
        entrees = list(obj.history.select_related("history_user").order_by("-history_date")[:60])
        sortie = []
        for i, h in enumerate(entrees):
            precedent = entrees[i + 1] if i + 1 < len(entrees) else None
            champs = []
            if precedent is not None:
                champs = [c.field for c in h.diff_against(precedent).changes if c.field != "updated_at"]
            sortie.append({"date": h.history_date, "auteur": nom(h.history_user) or "Système",
                           "type": self.TYPES.get(h.history_type, h.history_type), "statut": h.statut,
                           "champs": champs})
        return Response(sortie)


class ApercuView(EgliseBase):
    """Aperçu du texte enrichi tel qu'il sera affiché (mêmes blocs que l'API publique)."""

    def post(self, request):
        texte = str(request.data.get("texte", ""))[:balisage.LONGUEUR_MAX]
        propre = balisage.nettoyer(texte)
        medias = {}
        for m in Media.objects.all():
            medias[m.pk] = {"id": m.pk, "genre": m.type, "titre": m.titre, "legende": m.legende,
                            "image": request.build_absolute_uri(m.image.url) if m.image else None,
                            "video": ({"youtube_id": balisage.identifiant_youtube(m.video_url),
                                       "url": m.video_url} if m.type == "video" else None)}
        return Response({"blocs": balisage.en_blocs(propre, medias), "references": balisage.references_de(propre),
                         "nettoye": propre != texte.strip().replace("\r\n", "\n"), "texte_nettoye": propre})


class ApercuPublicView(EgliseBase):
    """Ce que voit le public (versions publiées uniquement), avant même l'activation du module."""

    def get(self, request):
        return Response(contenu_public(request))
