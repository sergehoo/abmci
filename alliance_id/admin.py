from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import AllianceId, DemandeRattachement


@admin.register(AllianceId)
class AllianceIdAdmin(SimpleHistoryAdmin):
    list_display = ("numero", "user", "statut", "version_carte", "created_at")
    list_filter = ("statut",)
    search_fields = ("numero", "user__email", "user__first_name", "user__last_name")
    readonly_fields = ("numero",)


@admin.register(DemandeRattachement)
class DemandeRattachementAdmin(admin.ModelAdmin):
    list_display = ("user", "eglise", "statut", "created_at", "traite_par")
    list_filter = ("statut", "eglise")
