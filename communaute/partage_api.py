"""API du partage universel (voir communaute.partage_universel).

- GET  partage/carte/?type=&id=        aperçu du contenu pour l'utilisateur, compteur réel de partages ;
- GET  partage/destinations/            conversations récentes, groupes, salons en direct où écrire ;
- POST partage/                         {contenu, commentaire, destinations: [...]} — chaque destination est traitée
                                        séparément (une erreur n'annule pas les autres) et vérifie ses propres droits.

Destinations internes : fil, groupe, story, message (conversation ou membre), salon (discussion d'un salon en direct,
diffusée par le serveur LiveKit). Externes (whatsapp, facebook, telegram, sms, copie, natif) : seulement comptées —
l'envoi hors d'Alliance Connect n'est pas mesurable et n'est jamais présenté comme effectué.
"""
import base64
import json

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from . import partage_universel as pu
from .models import Adhesion, Groupe, Publication, Story

EXTERNES = ("whatsapp", "facebook", "telegram", "sms", "copie", "natif")
INTERNES = ("fil", "groupe", "story", "message", "salon")
FLAG = {"fil": "reseau_social", "groupe": "reseau_social", "story": "stories", "message": "messagerie",
        "salon": "salons_priere"}
MAX_DESTINATIONS = 10
COULEURS_STORY = {"aube": "#3730A3", "nuit": "#0F172A", "olivier": "#3F6212", "pourpre": "#7E22CE", "sable": "#B45309",
                  "ocean": "#0E7490"}
# Contenus lisibles par tout membre : seuls ceux-là peuvent être diffusés dans la discussion éphémère d'un salon
DIFFUSABLES = ("verset", "media", "evenement", "formation", "plan", "temoignage")


class Refus(Exception):
    pass


def _nom(u):
    return (u.get_full_name() or u.username).strip()


def _public_ok(ref, o):
    """La source est-elle lisible hors connexion ? (une publication « Public » ne peut partager qu'un tel contenu)"""
    if ref["type"] in ("verset", "media", "formation", "plan", "vision"):
        return True
    if ref["type"] == "evenement":
        return bool(o and (o.public or (o.parent_id and o.parent.public)))
    return False


class PartageBase(APIView):
    permission_classes = [IsAuthenticated]

    def source(self, request, brut):
        try:
            ref = pu.normaliser(brut)
        except pu.ReferenceInvalide as e:
            raise Refus(str(e))
        if ref["type"] == "verset":
            c = pu.carte(request, ref)
            if not c["disponible"]:
                raise Refus(c["motif"])
            return ref, None
        o = pu.objet(ref, request.user)
        if o is None:
            raise Refus(pu.INDISPONIBLE)
        return ref, o


class CarteView(PartageBase):
    def get(self, request):
        q = request.query_params
        brut = {"type": q.get("type"), "id": q.get("id"), "fond": q.get("fond"), "libelle": q.get("libelle")}
        try:
            ref, o = self.source(request, brut)
        except Refus as e:
            return Response({"detail": str(e)}, status=404)
        return Response({"carte": pu.carte(request, ref), "partages": pu.compteur(ref), "public": _public_ok(ref, o)})


class DestinationsView(PartageBase):
    def get(self, request):
        flags = flags_for(request.user)
        u = request.user
        donnees = {"canaux": {c: bool(flags.get(f)) for c, f in FLAG.items()}, "conversations": [], "groupes": [],
                   "salons": []}
        if flags.get("messagerie"):
            from messagerie.api import _conversation
            from messagerie.models import Conversation, Participant
            moi = {p.conversation_id: p for p in Participant.objects.filter(user=u, actif=True)}
            convs = (Conversation.objects.filter(pk__in=moi.keys()).prefetch_related("participants__user__fidele")
                     .order_by("-dernier_message_le")[:12])
            for c in convs:
                d = _conversation(request, c, moi[c.pk])
                if not d["bloque"]:
                    donnees["conversations"].append({k: d[k] for k in ("id", "type", "titre", "photo")})
        if flags.get("reseau_social"):
            donnees["groupes"] = [{"id": g.pk, "nom": g.nom} for g in Groupe.objects.filter(
                actif=True, adhesions__user=u, adhesions__statut=Adhesion.Statut.ACTIF).order_by("nom").distinct()[:30]]
        if flags.get("salons_priere"):
            from spiritualite.models import SalonPriere
            donnees["salons"] = [{"id": s.pk, "titre": s.titre} for s in pu.salons_visibles(u).filter(
                statut=SalonPriere.Statut.EN_DIRECT, discussion=True, mode=SalonPriere.Mode.INTEGRE)[:10]]
        return Response(donnees)


class PartagerView(PartageBase):
    throttle_scope = "communaute-partage"

    def post(self, request):
        destinations = request.data.get("destinations")
        if not isinstance(destinations, list) or not destinations:
            return Response({"destinations": ["Choisissez au moins une destination."]}, status=400)
        if len(destinations) > MAX_DESTINATIONS:
            return Response({"destinations": [f"{MAX_DESTINATIONS} destinations au plus."]}, status=400)
        commentaire = str(request.data.get("commentaire") or "").strip()[:2000]
        try:
            ref, o = self.source(request, request.data.get("contenu"))
        except Refus as e:
            return Response({"contenu": [str(e)]}, status=400)
        flags = flags_for(request.user)
        resultats, internes, republie = [], 0, False
        for d in destinations:
            canal = str((d or {}).get("canal") or "") if isinstance(d, dict) else ""
            try:
                if canal in EXTERNES:
                    if ref["type"] == "publication" and o.groupe_id and o.groupe.visibilite != Groupe.Visibilite.PUBLIC:
                        raise Refus("Publication d'un groupe restreint : pas de partage hors de l'application.")
                    detail = {}
                elif canal in INTERNES:
                    if not flags.get(FLAG[canal]):
                        raise Refus("Cette destination n'est pas encore ouverte pour votre assemblée.")
                    with transaction.atomic():
                        detail = getattr(self, f"_{canal}")(request, ref, o, commentaire, d)
                    internes += 1
                    republie = republie or (ref["type"] == "publication" and canal in ("fil", "groupe"))
                else:
                    raise Refus("Destination inconnue.")
                pu.compter(ref, request.user, canal)
                resultats.append({"canal": canal, "ok": True, **detail})
            except (Refus, PermissionDenied) as e:
                resultats.append({"canal": canal, "ok": False, "detail": str(getattr(e, "detail", e))})
        if internes and not republie:  # une republication prévient déjà l'auteur (`republier`)
            self._prevenir_auteur(request, ref, o)
        ok = any(r["ok"] for r in resultats)
        donnees = {"resultats": resultats, "partages": pu.compteur(ref)}
        if not ok:  # message lisible pour les clients qui n'affichent que « detail »
            donnees["detail"] = next((r["detail"] for r in resultats if r.get("detail")), "Partage impossible.")
        return Response(donnees, status=status.HTTP_201_CREATED if ok else status.HTTP_400_BAD_REQUEST)

    # ------------------------------------------------------------------------------------------ destinations
    def _publication(self, request, ref, o, commentaire, groupe=None, visibilite=None):
        if ref["type"] == "publication":
            from .api import republier
            r = republier(request.user, o, commentaire, groupe, visibilite, compter=False)
            return {"publication": r.pk}
        f = getattr(request.user, "fidele", None)
        if groupe is not None:
            visibilite = Publication.Visibilite.TOUS
        elif visibilite == Publication.Visibilite.PUBLIC and not _public_ok(ref, o):
            visibilite = Publication.Visibilite.TOUS  # contenu réservé aux membres : jamais rendu public par un partage
        p = Publication.objects.create(auteur=request.user, texte=commentaire, groupe=groupe,
                                       visibilite=visibilite or Publication.Visibilite.TOUS,
                                       eglise_id=f.eglise_id if f else None, contenu=ref)
        return {"publication": p.pk}

    def _fil(self, request, ref, o, commentaire, d):
        visibilite = d.get("visibilite") or Publication.Visibilite.TOUS
        if visibilite not in Publication.Visibilite.values:
            raise Refus("Visibilité inconnue.")
        return self._publication(request, ref, o, commentaire, visibilite=visibilite)

    def _groupe(self, request, ref, o, commentaire, d):
        g = Groupe.objects.filter(pk=d.get("groupe") if str(d.get("groupe")).isdigit() else 0, actif=True).first()
        if g is None or not Adhesion.objects.filter(groupe=g, user=request.user, statut=Adhesion.Statut.ACTIF).exists():
            raise Refus("Rejoignez ce groupe pour y partager.")
        return {**self._publication(request, ref, o, commentaire, groupe=g), "groupe": g.pk}

    def _story(self, request, ref, o, commentaire, d):
        from .stories import DUREE
        f = getattr(request.user, "fidele", None)
        audience = d.get("audience") or Story.Audience.TOUS
        if audience not in Story.Audience.values:
            raise Refus("Audience inconnue.")
        couleur = COULEURS_STORY.get(ref.get("fond") or d.get("fond"), "#3730A3")
        s = Story.objects.create(auteur=request.user, texte=commentaire[:300], couleur=couleur, audience=audience,
                                 eglise_id=f.eglise_id if f else None, expire_le=timezone.now() + DUREE, contenu=ref)
        return {"story": s.pk}

    def _message(self, request, ref, o, commentaire, d):
        from django.contrib.auth import get_user_model
        from messagerie.api import presenter_message
        from messagerie.models import Conversation, Message, Participant
        from messagerie.services import bloque_entre, diffuser, notifier, peut_contacter
        u = request.user
        if str(d.get("conversation") or "").isdigit():
            moi = Participant.objects.filter(conversation_id=int(d["conversation"]), user=u, actif=True) \
                .select_related("conversation").first()
            if moi is None:
                raise Refus("Conversation introuvable.")
            conv = moi.conversation
        elif str(d.get("user") or "").isdigit():
            cible = get_user_model().objects.filter(pk=int(d["user"]), is_active=True).first()
            if cible is None or cible.pk == u.pk or not peut_contacter(u, cible):
                raise Refus("Vous ne pouvez pas écrire à cette personne.")
            conv, _ = Conversation.objects.get_or_create(cle_privee=Conversation.cle_pour(u.pk, cible.pk),
                                                         defaults={"type": Conversation.Type.PRIVEE, "created_by": u})
            for x in (u, cible):
                Participant.objects.update_or_create(conversation=conv, user=x, defaults={"actif": True})
            moi = Participant.objects.get(conversation=conv, user=u)
        else:
            raise Refus("Choisissez une conversation ou un membre.")
        participants = list(Participant.objects.filter(conversation=conv, actif=True))
        if conv.type == Conversation.Type.PRIVEE and any(bloque_entre(u.pk, p.user_id) for p in participants if p.user_id != u.pk):
            raise Refus("Cette conversation est bloquée.")
        m = Message.objects.create(conversation=conv, auteur=u, type=Message.Type.TEXTE, texte=commentaire, contenu=ref)
        Conversation.objects.filter(pk=conv.pk).update(dernier_message_le=m.created_at)
        Participant.objects.filter(pk=moi.pk).update(dernier_lu=m, dernier_lu_le=timezone.now())
        tous = [p.user_id for p in participants]
        a_prevenir = [p.user_id for p in participants if p.user_id != u.pk and not p.muet]
        nom, titre = _nom(u), conv.titre
        donnees = {"type": "message", "message": presenter_message(request, m)}
        transaction.on_commit(lambda: (diffuser(tous, donnees), notifier(a_prevenir, nom, conv.pk, titre)))
        return {"conversation": conv.pk, "message": m.pk}

    def _salon(self, request, ref, o, commentaire, d):
        from spiritualite import livekit
        from spiritualite.models import SalonPriere
        s = pu.salons_visibles(request.user).filter(pk=d.get("salon") if str(d.get("salon")).isdigit() else 0).first()
        if s is None or s.statut != SalonPriere.Statut.EN_DIRECT or not s.discussion or s.mode != SalonPriere.Mode.INTEGRE:
            raise Refus("Ce salon n'est pas en direct ou sa discussion est fermée.")
        lisible = ref["type"] in DIFFUSABLES or (ref["type"] == "salon" and o.pk == s.pk) or (
            ref["type"] == "publication" and not o.groupe_id
            and o.visibilite in (Publication.Visibilite.TOUS, Publication.Visibilite.PUBLIC))
        if not lisible:
            raise Refus("Ce contenu n'est pas visible de tous les participants du salon.")
        charge = {"de": _nom(request.user), "commentaire": commentaire[:500], "carte": pu.carte(request, ref)}
        try:
            livekit.service("SendData", s.salle, {
                "room": s.salle, "data": base64.b64encode(json.dumps(charge).encode()).decode(), "kind": "RELIABLE",
                "topic": "partage"})
        except livekit.ServiceIndisponible:
            raise Refus("Le salon est momentanément injoignable.")
        return {"salon": s.pk}

    def _prevenir_auteur(self, request, ref, o):
        """L'auteur d'un contenu membre (publication, témoignage) est prévenu, selon ses préférences."""
        from .models import PreferencesCommunaute
        auteur = pu.auteur_de(ref, o)
        if auteur is None or auteur.pk == request.user.pk:
            return
        if not PreferencesCommunaute.de(auteur.pk).notif_republications:
            return
        prenom = (request.user.first_name or "Un membre").strip()

        def envoyer():
            try:
                from abmci.services.notifications import push_inapp_notification
                push_inapp_notification([auteur.pk], type="PARTAGE", title="Contenu partagé",
                                        body=f"{prenom} a partagé votre {pu.LIBELLES[ref['type']].lower()}.",
                                        data={"type": "PARTAGE", "contenu_type": ref["type"], "contenu_id": ref["id"]})
            except Exception:  # le partage est enregistré même si la notification échoue
                pass
        transaction.on_commit(envoyer)
