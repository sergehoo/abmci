from django.contrib import admin

from .models import Adhesion, Blocage, Commentaire, Groupe, Publication, Signalement


@admin.register(Groupe)
class GroupeAdmin(admin.ModelAdmin):
    list_display = ("nom", "categorie", "visibilite", "eglise", "actif")
    list_filter = ("categorie", "visibilite", "actif")


@admin.register(Publication)
class PublicationAdmin(admin.ModelAdmin):
    list_display = ("pk", "auteur", "groupe", "eglise", "created_at", "masque")
    list_filter = ("masque",)


@admin.register(Signalement)
class SignalementAdmin(admin.ModelAdmin):
    list_display = ("pk", "motif", "statut", "created_at")
    list_filter = ("statut", "motif")


admin.site.register(Commentaire)
admin.site.register(Adhesion)
admin.site.register(Blocage)
