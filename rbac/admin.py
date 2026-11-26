"""Gestion technique des rôles, attributions et feature flags (Django Admin, en attendant l'écran
« Paramètres » de l'administration React)."""
from django import forms
from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .catalogue import ACTIONS, MODULES
from .models import AccessRole, FeatureFlag, ParametresMobile, RoleAssignment

_CHOIX = [(f"{m}.{a}", f"{ml} — {al}") for m, ml in MODULES.items() for a, al in ACTIONS.items()]


class AccessRoleForm(forms.ModelForm):
    permissions = forms.MultipleChoiceField(choices=_CHOIX, required=False,
                                            widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = AccessRole
        fields = "__all__"


@admin.register(AccessRole)
class AccessRoleAdmin(SimpleHistoryAdmin):
    form = AccessRoleForm
    list_display = ("name", "code", "portee", "is_active", "nb_permissions")
    list_filter = ("portee", "is_active")
    search_fields = ("name", "code")

    @admin.display(description="permissions")
    def nb_permissions(self, obj):
        return len(obj.permissions or [])


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(SimpleHistoryAdmin):
    list_display = ("user", "role", "eglise", "is_active", "created_at", "created_by")
    list_filter = ("role", "eglise", "is_active")
    search_fields = ("user__username", "user__email", "user__first_name", "user__last_name")
    autocomplete_fields = ("user",)
    readonly_fields = ("created_at", "created_by")

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(FeatureFlag)
class FeatureFlagAdmin(SimpleHistoryAdmin):
    list_display = ("code", "label", "enabled", "updated_at")
    list_filter = ("enabled",)
    search_fields = ("code", "label")
    filter_horizontal = ("eglises",)


@admin.register(ParametresMobile)
class ParametresMobileAdmin(SimpleHistoryAdmin):
    list_display = ("__str__", "build_minimum_android", "build_recommande_android", "maintenance", "updated_at")

    def has_add_permission(self, request):
        return not ParametresMobile.objects.exists()  # une seule ligne
