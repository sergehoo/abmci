"""API v2 de la messagerie (JWT, flag « messagerie »).

L'envoi passe par REST (validation, limitation de débit) ; la réception est instantanée par WebSocket
(`ws/messagerie/`) et, hors connexion, par une notification push sans contenu."""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import BigIntegerField, Count, F, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from .models import Conversation, Message, Participant
from .services import bloque_entre, diffuser, notifier, peut_contacter

User = get_user_model()
MAX_FICHIER = 10 * 1024 * 1024
EXTENSIONS = {
    Message.Type.IMAGE: {"jpg", "jpeg", "png", "webp"},
    Message.Type.AUDIO: {"m4a", "aac", "mp3", "ogg", "opus", "wav"},
    Message.Type.FICHIER: {"pdf"},
}
MAX_PARTICIPANTS = 50


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else "Compte supprimé"


def _photo(request, u):
    f = getattr(u, "fidele", None) if u else None
    return request.build_absolute_uri(f.photo.url) if f and f.photo else None


def presenter_message(request, m):
    return {
        "id": m.pk, "conversation": m.conversation_id, "type": m.type,
        "auteur": {"id": m.auteur_id, "nom": _nom(m.auteur)} if m.auteur_id else None,
        "texte": "" if m.supprime else m.texte,
        "fichier": request.build_absolute_uri(m.fichier.url) if m.fichier and not m.supprime else None,
        "nom_fichier": "" if m.supprime else m.nom_fichier,
        "created_at": m.created_at.isoformat(), "supprime": m.supprime,
        # Partage universel : carte du contenu partagé, recalculée avec les droits du lecteur
        "contenu": None if m.supprime or not m.contenu else _carte(request, m.contenu),
    }


def _carte(request, ref):
    from communaute.partage_universel import carte
    return carte(request, ref)


def _apercu(m):
    if m is None:
        return None
    if m.supprime:
        texte = "Message supprimé"
    else:
        texte = {"image": "Photo", "audio": "Message vocal", "fichier": m.nom_fichier or "Fichier"}.get(m.type, m.texte)
        if m.contenu and not m.texte:
            texte = "Contenu partagé"
    return {"texte": texte[:120], "auteur_id": m.auteur_id, "created_at": m.created_at.isoformat()}


class MessagerieView(APIView):
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not flags_for(request.user).get("messagerie"):
            raise PermissionDenied("La messagerie n'est pas encore ouverte pour votre assemblée.")

    def participation(self, request, pk):
        return get_object_or_404(Participant.objects.select_related("conversation"), conversation_id=pk,
                                 user=request.user, actif=True)


def _conversation(request, conv, moi):
    autres = [p for p in conv.participants.all() if p.user_id != request.user.pk and p.actif]
    if conv.type == Conversation.Type.PRIVEE and autres:
        autre = autres[0].user
        titre, photo = _nom(autre), _photo(request, autre)
        bloque = bloque_entre(request.user.pk, autre.pk)
    else:
        titre = conv.titre or ", ".join(_nom(p.user) for p in autres[:3])
        photo, bloque = None, False
    dernier = conv.messages.select_related("auteur").order_by("-pk").first()
    return {
        "id": conv.pk, "type": conv.type, "titre": titre, "photo": photo, "bloque": bloque,
        "participants": [{"id": p.user_id, "nom": _nom(p.user), "role": p.role} for p in conv.participants.all() if p.actif],
        "dernier_message": _apercu(dernier), "non_lus": getattr(conv, "nb_non_lus", 0) or 0,
        "muet": moi.muet, "admin": moi.role == Participant.Role.ADMIN,
    }


class ConversationsView(MessagerieView):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def queryset(self, request):
        dernier_lu = Participant.objects.filter(conversation=OuterRef("pk"), user=request.user).values("dernier_lu_id")[:1]
        return (Conversation.objects.filter(participants__user=request.user, participants__actif=True)
                .annotate(lu=Coalesce(Subquery(dernier_lu), 0, output_field=BigIntegerField()))  # jamais lu : tous les messages comptent
                .annotate(nb_non_lus=Count("messages", distinct=True,
                                           filter=Q(messages__pk__gt=F("lu")) & ~Q(messages__auteur=request.user)
                                           & Q(messages__supprime=False)))
                .prefetch_related("participants__user__fidele").order_by(F("dernier_message_le").desc(nulls_last=True)))

    def get(self, request):
        moi = {p.conversation_id: p for p in Participant.objects.filter(user=request.user, actif=True)}
        convs = self.queryset(request)[:100]
        return Response([_conversation(request, c, moi[c.pk]) for c in convs if c.pk in moi])

    def post(self, request):
        type_ = request.data.get("type", Conversation.Type.PRIVEE)
        if type_ == Conversation.Type.PRIVEE:
            cible = get_object_or_404(User, pk=request.data.get("user") or 0)
            if not peut_contacter(request.user, cible):
                raise PermissionDenied("Vous ne pouvez pas écrire à cette personne.")
            with transaction.atomic():
                conv, _ = Conversation.objects.get_or_create(
                    cle_privee=Conversation.cle_pour(request.user.pk, cible.pk),
                    defaults={"type": type_, "created_by": request.user})
                for u in (request.user, cible):
                    Participant.objects.update_or_create(conversation=conv, user=u, defaults={"actif": True})
        elif type_ == Conversation.Type.GROUPE:
            titre = (request.data.get("titre") or "").strip()[:120]
            ids = {int(i) for i in (request.data.get("participants") or []) if str(i).isdigit()} - {request.user.pk}
            if not titre or not ids:
                return Response({"detail": "Donnez un titre et choisissez au moins une personne."}, status=400)
            if len(ids) >= MAX_PARTICIPANTS:
                return Response({"detail": f"{MAX_PARTICIPANTS} participants au plus."}, status=400)
            membres = [u for u in User.objects.filter(pk__in=ids) if peut_contacter(request.user, u)]
            if not membres:
                raise PermissionDenied("Aucune de ces personnes ne peut être ajoutée.")
            with transaction.atomic():
                conv = Conversation.objects.create(type=type_, titre=titre, created_by=request.user)
                Participant.objects.create(conversation=conv, user=request.user, role=Participant.Role.ADMIN)
                Participant.objects.bulk_create([Participant(conversation=conv, user=u) for u in membres])
        else:
            return Response({"type": ["Type attendu : privee ou groupe."]}, status=400)
        moi = Participant.objects.get(conversation=conv, user=request.user)
        conv = self.queryset(request).get(pk=conv.pk)
        return Response(_conversation(request, conv, moi), status=status.HTTP_201_CREATED)


class MessagesView(MessagerieView):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request, pk):
        self.participation(request, pk)
        from communaute.api import bloques_de
        qs = Message.objects.filter(conversation_id=pk).exclude(auteur_id__in=bloques_de(request.user)) \
            .select_related("auteur").order_by("-pk")
        avant = request.query_params.get("avant")
        if avant and avant.isdigit():
            qs = qs.filter(pk__lt=int(avant))
        lot = list(qs[:30])
        lecteurs = [{"user": p.user_id, "dernier_lu": p.dernier_lu_id}
                    for p in Participant.objects.filter(conversation_id=pk, actif=True).exclude(user=request.user)]
        return Response({"messages": [presenter_message(request, m) for m in reversed(lot)],
                         "plus_anciens": len(lot) == 30, "lectures": lecteurs})

    def post(self, request, pk):
        moi = self.participation(request, pk)
        conv = moi.conversation
        participants = list(Participant.objects.filter(conversation=conv, actif=True).select_related("user"))
        if conv.type == Conversation.Type.PRIVEE and any(
                bloque_entre(request.user.pk, p.user_id) for p in participants if p.user_id != request.user.pk):
            raise PermissionDenied("Cette conversation est bloquée.")
        texte = (request.data.get("texte") or "").strip()
        fichier = request.FILES.get("fichier")
        type_ = Message.Type.TEXTE
        if fichier:
            ext = fichier.name.rsplit(".", 1)[-1].lower() if "." in fichier.name else ""
            type_ = next((t for t, exts in EXTENSIONS.items() if ext in exts), None)
            if type_ is None:
                return Response({"fichier": ["Formats acceptés : photo (JPEG, PNG, WebP), vocal (M4A, AAC, MP3, OGG), PDF."]},
                                status=400)
            if fichier.size > MAX_FICHIER:
                return Response({"fichier": ["Fichier limité à 10 Mo."]}, status=400)
        elif not texte:
            return Response({"texte": ["Message vide."]}, status=400)
        if len(texte) > 4000:
            return Response({"texte": ["4 000 caractères au plus."]}, status=400)
        with transaction.atomic():
            m = Message.objects.create(conversation=conv, auteur=request.user, type=type_, texte=texte,
                                       fichier=fichier or "", nom_fichier=(fichier.name[:200] if fichier else ""))
            Conversation.objects.filter(pk=conv.pk).update(dernier_message_le=m.created_at)
            Participant.objects.filter(pk=moi.pk).update(dernier_lu=m, dernier_lu_le=timezone.now())
        donnees = {"type": "message", "message": presenter_message(request, m)}
        tous = [p.user_id for p in participants]
        a_prevenir = [p.user_id for p in participants if p.user_id != request.user.pk and not p.muet]
        nom = _nom(request.user)
        transaction.on_commit(lambda: (diffuser(tous, donnees), notifier(a_prevenir, nom, conv.pk, conv.titre)))
        return Response(donnees["message"], status=status.HTTP_201_CREATED)


class LuView(MessagerieView):
    def post(self, request, pk):
        moi = self.participation(request, pk)
        m = get_object_or_404(Message, pk=request.data.get("message") or 0, conversation_id=pk)
        if moi.dernier_lu_id is None or m.pk > moi.dernier_lu_id:
            Participant.objects.filter(pk=moi.pk).update(dernier_lu=m, dernier_lu_le=timezone.now())
            autres = Participant.objects.filter(conversation_id=pk, actif=True).exclude(user=request.user)
            diffuser(autres.values_list("user_id", flat=True),
                     {"type": "lecture", "conversation": pk, "user": request.user.pk, "message": m.pk})
        return Response({"dernier_lu": max(m.pk, moi.dernier_lu_id or 0)})


class MessageView(MessagerieView):
    def delete(self, request, pk):
        m = get_object_or_404(Message, pk=pk, auteur=request.user, conversation__participants__user=request.user)
        if m.fichier:
            m.fichier.delete(save=False)
        m.supprime, m.texte, m.nom_fichier = True, "", ""
        m.save(update_fields=["supprime", "texte", "fichier", "nom_fichier"])
        diffuser(Participant.objects.filter(conversation_id=m.conversation_id, actif=True).values_list("user_id", flat=True),
                 {"type": "suppression", "conversation": m.conversation_id, "message": m.pk})
        return Response(status=status.HTTP_204_NO_CONTENT)


class ParticipantsView(MessagerieView):
    """Conversation collective : ajout / retrait par un administrateur, départ, sourdine."""

    def post(self, request, pk):
        moi = self.participation(request, pk)
        conv = moi.conversation
        action = request.data.get("action")
        if action == "quitter":
            Participant.objects.filter(pk=moi.pk).update(actif=False)
            return Response(status=status.HTTP_204_NO_CONTENT)
        if action == "muet":
            Participant.objects.filter(pk=moi.pk).update(muet=bool(request.data.get("muet")))
            return Response({"muet": bool(request.data.get("muet"))})
        if conv.type != Conversation.Type.GROUPE or moi.role != Participant.Role.ADMIN:
            raise PermissionDenied("Réservé aux administrateurs de la conversation.")
        cible = get_object_or_404(User, pk=request.data.get("user") or 0)
        if action == "ajouter":
            if Participant.objects.filter(conversation=conv, actif=True).count() >= MAX_PARTICIPANTS:
                return Response({"detail": f"{MAX_PARTICIPANTS} participants au plus."}, status=400)
            if not peut_contacter(request.user, cible):
                raise PermissionDenied("Vous ne pouvez pas ajouter cette personne.")
            Participant.objects.update_or_create(conversation=conv, user=cible, defaults={"actif": True})
        elif action == "retirer":
            Participant.objects.filter(conversation=conv, user=cible).update(actif=False)
        else:
            return Response({"action": ["Action inconnue."]}, status=400)
        return Response({"ok": True})


class ContactsView(MessagerieView):
    """Personnes joignables (même assemblée ou groupe commun), recherche par nom."""

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response([])
        f = getattr(request.user, "fidele", None)
        from communaute.models import Adhesion
        mes_groupes = Adhesion.objects.filter(user=request.user, statut=Adhesion.Statut.ACTIF).values("groupe_id")
        portee = Q(adhesions_groupes__groupe_id__in=mes_groupes, adhesions_groupes__statut=Adhesion.Statut.ACTIF)
        if f and f.eglise_id:
            portee |= Q(fidele__eglise_id=f.eglise_id)
        from communaute.api import bloques_de
        users = (User.objects.filter(is_active=True).filter(portee)
                 .filter(Q(first_name__icontains=q) | Q(last_name__icontains=q))
                 .exclude(pk=request.user.pk).exclude(pk__in=bloques_de(request.user))
                 .select_related("fidele__eglise").distinct().order_by("last_name", "first_name")[:20])
        return Response([{"id": u.pk, "nom": _nom(u), "photo": _photo(request, u),
                          "eglise": u.fidele.eglise.name if getattr(u, "fidele", None) and u.fidele.eglise_id else None}
                         for u in users])

