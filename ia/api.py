"""Assistant spirituel — application (JWT) et portail (session). Flag « ia ». Historique strictement privé."""
from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response

from abmci.services.acces import VueModule

from . import assistant
from . import client as ia
from .models import Conversation, Message

MENTION = "Réponse générée par une intelligence artificielle à partir de la Bible et des enseignements publiés : " \
          "elle ne remplace pas l'accompagnement d'un pasteur."


class Base(VueModule):
    flag = "ia"
    permission_apercu = "ia.view"
    message_ferme = "L'assistant spirituel n'est pas encore ouvert."


def message_data(m):
    return {"id": m.pk, "role": m.role, "texte": m.texte, "citations": m.citations, "orientation": m.orientation,
            "urgence": m.urgence, "le": m.created_at}


def conversation_data(c, messages=False):
    data = {"id": c.pk, "titre": c.titre, "le": c.updated_at}
    if messages:
        data["messages"] = [message_data(m) for m in c.messages.all()]
    return data


class ConversationsView(Base):
    def get(self, request):
        return Response({"configure": ia.configuree(), "quota_restant": ia.quota_restant(request.user, "assistant"),
                         "mention": MENTION,
                         "conversations": [conversation_data(c) for c in Conversation.objects.filter(user=request.user)[:50]]})


class QuestionSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=2000, trim_whitespace=True)
    conversation = serializers.IntegerField(required=False, allow_null=True)


class QuestionView(Base):
    ecritures_limitees = "communaute-ecriture"

    def post(self, request):
        ser = QuestionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        if ia.quota_restant(request.user, "assistant") == 0:
            return Response({"detail": "Vous avez atteint le nombre de questions du jour. À demain !"}, status=429)
        c = (get_object_or_404(Conversation, pk=v["conversation"], user=request.user) if v.get("conversation")
             else None)
        historique = [(m.role, m.texte) for m in c.messages.all()] if c else []
        try:
            texte, citations, orientation, urgence = assistant.repondre(request.user, historique, v["question"])
        except ia.IAIndisponible as e:
            return Response({"detail": e.message}, status=e.statut)
        with transaction.atomic():
            if c is None:
                c = Conversation.objects.create(user=request.user, titre=v["question"][:120])
            Message.objects.create(conversation=c, role=Message.Role.USER, texte=v["question"])
            m = Message.objects.create(conversation=c, role=Message.Role.ASSISTANT, texte=texte, citations=citations,
                                       orientation=orientation, urgence=urgence)
            Conversation.objects.filter(pk=c.pk).update(updated_at=timezone.now())
        return Response({"conversation": c.pk, "message": message_data(m), "mention": MENTION,
                         "quota_restant": ia.quota_restant(request.user, "assistant")}, status=status.HTTP_201_CREATED)


class ConversationView(Base):
    def get(self, request, pk):
        return Response(conversation_data(get_object_or_404(Conversation, pk=pk, user=request.user), messages=True))

    def delete(self, request, pk):
        Conversation.objects.filter(pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def purger():
    """Tâche : suppression des conversations inactives au-delà de la durée de conservation."""
    from django.conf import settings
    limite = timezone.now() - timedelta(days=settings.IA_CONSERVATION_JOURS)
    anciennes = Conversation.objects.filter(updated_at__lt=limite)
    n = anciennes.count()
    anciennes.delete()
    return n
