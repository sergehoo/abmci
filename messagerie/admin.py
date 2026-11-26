from django.contrib import admin

from .models import Conversation, Participant


class ParticipantInline(admin.TabularInline):
    model = Participant
    extra = 0
    fields = ("user", "role", "actif", "muet")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    """Métadonnées seulement : le contenu des messages privés n'est pas exposé dans l'administration."""
    list_display = ("pk", "type", "titre", "created_at", "dernier_message_le")
    inlines = [ParticipantInline]
