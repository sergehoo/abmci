"""Stories (cahier INN-04) : photo ou texte visible 24 h, audience « communauté » ou « assemblée », vues et
réactions ; l'auteur voit qui a vu sa story. Flag « stories ». Mêmes règles de blocage et de modération que le fil."""
import re
from datetime import timedelta

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from . import partage_universel
from .api import MAX_IMAGE_OCTETS, FORMATS, _auteur, bloques_de
from .models import Reaction, Story, StoryVue

DUREE = timedelta(hours=24)
COULEUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


class StoriesBase(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not flags_for(request.user).get("stories"):
            raise PermissionDenied("Les stories ne sont pas encore ouvertes pour votre assemblée.")


def stories_visibles(user):
    f = getattr(user, "fidele", None)
    eglise = f.eglise_id if f else None
    regles = Q(audience=Story.Audience.TOUS) | Q(auteur=user)
    if eglise:
        regles |= Q(audience=Story.Audience.ASSEMBLEE, eglise_id=eglise)
    return (Story.objects.filter(expire_le__gt=timezone.now()).filter(Q(masque=False) | Q(auteur=user))
            .exclude(auteur_id__in=bloques_de(user)).filter(regles))


def _story(request, s, vues_moi):
    vue = vues_moi.get(s.pk)
    return {"id": s.pk, "image": request.build_absolute_uri(s.image.url) if s.image else None, "texte": s.texte,
            "couleur": s.couleur, "created_at": s.created_at.isoformat(), "expire_le": s.expire_le.isoformat(),
            "vue": vue is not None, "ma_reaction": (vue.reaction or None) if vue else None,
            "masque": s.masque if s.auteur_id == request.user.pk else False,
            # Partage universel : carte du contenu partagé (verset, prédication…), selon les droits du lecteur
            "contenu": partage_universel.carte(request, s.contenu) if s.contenu else None}


class StoriesView(StoriesBase):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        stories = list(stories_visibles(request.user).select_related("auteur__fidele__eglise").order_by("created_at"))
        vues_moi = {v.story_id: v for v in StoryVue.objects.filter(user=request.user, story__in=stories)}
        groupes = {}
        for s in stories:
            groupes.setdefault(s.auteur_id, {"auteur": _auteur(request, s.auteur), "stories": []})
            groupes[s.auteur_id]["stories"].append(_story(request, s, vues_moi))
        resultat = list(groupes.values())
        for g in resultat:
            g["toutes_vues"] = all(x["vue"] for x in g["stories"])
        # Les miennes d'abord, puis celles non vues, puis les plus récentes
        resultat.sort(key=lambda g: (g["auteur"]["id"] != request.user.pk, g["toutes_vues"],
                                     -max(1, len(g["stories"]))))
        return Response(resultat)

    def post(self, request):
        image = request.FILES.get("image")
        texte = (request.data.get("texte") or "").strip()
        couleur = request.data.get("couleur") or "#3730A3"
        audience = request.data.get("audience") or Story.Audience.TOUS
        if audience not in Story.Audience.values or not COULEUR.match(couleur):
            return Response({"detail": "Audience ou couleur invalide."}, status=400)
        if not image and not texte:
            return Response({"detail": "Ajoutez une photo ou un texte."}, status=400)
        if len(texte) > 300:
            return Response({"texte": ["300 caractères au plus."]}, status=400)
        if image:
            if image.size > MAX_IMAGE_OCTETS or (image.name.rsplit(".", 1)[-1] or "").lower() not in FORMATS:
                return Response({"image": ["Photo JPEG, PNG ou WebP de 5 Mo au plus."]}, status=400)
            from PIL import Image
            try:
                Image.open(image).verify()
                image.seek(0)
            except Exception:
                return Response({"image": ["Fichier image illisible."]}, status=400)
        f = getattr(request.user, "fidele", None)
        s = Story.objects.create(auteur=request.user, image=image or "", texte=texte, couleur=couleur, audience=audience,
                                 eglise_id=f.eglise_id if f else None, expire_le=timezone.now() + DUREE)
        return Response(_story(request, s, {}), status=status.HTTP_201_CREATED)


class StoryVueView(StoriesBase):
    def post(self, request, pk):
        s = get_object_or_404(stories_visibles(request.user), pk=pk)
        reaction = request.data.get("reaction")
        if reaction and reaction not in Reaction.Type.values:
            return Response({"reaction": ["Réaction inconnue."]}, status=400)
        if s.auteur_id == request.user.pk:
            return Response({"vue": True})  # l'auteur ne compte pas comme spectateur
        vue, _ = StoryVue.objects.get_or_create(story=s, user=request.user)
        if reaction is not None:
            vue.reaction = reaction or ""
            vue.save(update_fields=["reaction"])
        return Response({"vue": True, "ma_reaction": vue.reaction or None})


class StoryDetailView(StoriesBase):
    def get(self, request, pk):
        """Spectateurs (réservé à l'auteur)."""
        s = get_object_or_404(Story, pk=pk, auteur=request.user)
        vues = s.vues.select_related("user").order_by("-vue_le")
        return Response({"vues": vues.count(), "spectateurs": [
            {"id": v.user_id, "nom": (v.user.get_full_name() or v.user.username), "vue_le": v.vue_le.isoformat(),
             "reaction": v.reaction or None} for v in vues[:200]]})

    def delete(self, request, pk):
        s = get_object_or_404(Story, pk=pk, auteur=request.user)
        if s.image:
            s.image.delete(save=False)
        s.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
