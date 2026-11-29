"""Ancienne interface d'administration (Django Templates) retirée : ses pages redirigent vers la console React.

Seules les vues réservées au personnel (StaffRequiredMixin, @staff_required) sont visées : les pages publiques
servies par les mêmes applications (politique de confidentialité, politique de sécurité des enfants, suppression de
compte, réinitialisation du mot de passe, complément de profil, pages publiques d'événement) restent intactes, de
même que Django Admin (administration technique) et les API.
Retour arrière sans redéploiement de code : ANCIENNE_INTERFACE=1 dans .env puis redémarrage."""
from django.conf import settings
from django.http import HttpResponseRedirect

from abmci.access import StaffRequiredMixin

# Nom d'URL de l'ancienne page → page équivalente de la console (à défaut : tableau de bord de la console)
DESTINATIONS = {
    "home": "/console/",
    "membres": "/console/fideles", "membre": "/console/fideles", "suivie": "/console/fideles",
    "fidele_create": "/console/fideles/nouveau", "fidele_update": "/console/fideles",
    "fidele_delete": "/console/fideles/corbeille", "fidele_transfer": "/console/fideles/rattachements",
    "donation-list": "/console/finances/dons", "donation-detail": "/console/finances/dons",
    "problemreport_list": "/console/pastorale/besoins", "problemreport_detail": "/console/pastorale/besoins",
    "problemreport_update": "/console/pastorale/besoins", "problemreport_delete": "/console/pastorale/besoins",
    "problemreport_assign": "/console/pastorale/besoins", "problemreport_change_status": "/console/pastorale/besoins",
    "problemreport_stats": "/console/pastorale/besoins",
    "pastorale_index": "/console/pastorale/rendez-vous", "pastorale_rdv": "/console/pastorale/rendez-vous",
    "pastorale_rdv_create": "/console/pastorale/rendez-vous", "pastorale_visites": "/console/pastorale/rendez-vous",
    "pastorale_permanences": "/console/pastorale/disponibilites", "createpermanence": "/console/pastorale/disponibilites",
    "event-calend": "/console/evenements", "event-list": "/console/evenements",
    "evenement_create": "/console/evenements/nouveau", "evenement_update": "/console/evenements",
    "evenement_delete": "/console/evenements", "evenement_occurrences": "/console/evenements",
    "formations_index": "/console/formations", "formation_create": "/console/formations",
    "formation_detail": "/console/formations", "formation_update": "/console/formations",
    "formation_session_create": "/console/formations", "formation_session_detail": "/console/formations",
    "formation_session_update": "/console/formations", "formation_session_delete": "/console/formations",
    "formation_module_create": "/console/formations", "formation_presence_toggle": "/console/formations",
}
# Pages de gestion d'Eden : toutes vers la pastorale de la console
for _nom in ("fiancailles-list", "fiancailles-create", "fiancailles-detail", "fiancailles-update", "fiancailles-delete",
             "mariage-list", "mariage-create", "mariage-detail", "mariage-update", "mariage-delete"):
    DESTINATIONS[_nom] = "/console/pastorale/eden"


def est_back_office(view_func):
    classe = getattr(view_func, "view_class", None)
    return bool((classe and issubclass(classe, StaffRequiredMixin)) or getattr(view_func, "back_office", False))


class AncienneInterfaceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if getattr(settings, "ANCIENNE_INTERFACE", False):
            return None
        # Ancienne page de connexion du back-office (pas celle d'allauth : liens des e-mails de réinitialisation)
        if request.path == "/login/":
            return HttpResponseRedirect("/console/connexion")
        if not est_back_office(view_func):
            return None
        nom = getattr(getattr(request, "resolver_match", None), "url_name", None)
        return HttpResponseRedirect(DESTINATIONS.get(nom, "/console/"))
