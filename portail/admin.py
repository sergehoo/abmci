from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Invitation, PagePortail, ParametresPortail


@admin.register(PagePortail)
class PagePortailAdmin(SimpleHistoryAdmin):
    list_display = ("titre", "slug", "publiee", "ordre", "updated_at")
    list_filter = ("publiee",)
    prepopulated_fields = {"slug": ("titre",)}


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ("jeton", "auteur", "evenement", "vues", "active", "created_at")
    list_filter = ("active",)
    raw_id_fields = ("auteur", "evenement")
    readonly_fields = ("jeton", "vues")


@admin.register(ParametresPortail)
class ParametresPortailAdmin(SimpleHistoryAdmin):
    list_display = ("__str__", "youtube_chaine", "updated_at")
