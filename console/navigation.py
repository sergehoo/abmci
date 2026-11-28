"""Navigation de l'administration, calculée côté serveur : un module n'apparaît que s'il est autorisé,
activé (feature flag éventuel) et disposant d'un écran réel — React (« spa ») ou ancien back-office
(« legacy », coexistence pendant la migration). Aucun écran fictif."""
from django.urls import NoReverseMatch, reverse

from abmci.access import is_backoffice_user

# (code, libellé, icône lucide, permission, flag, entrées)
# entrée : (libellé, type, cible, permission facultative)
#   spa    → chemin React relatif à /console/
#   legacy → nom d'URL de l'ancien back-office Django (réservé au staff)
#   admin  → nom d'URL Django Admin (opérations techniques)
MODULES = [
    ("dashboard", "Tableau de bord", "layout-dashboard", "dashboard.view", None, [
        ("Vue générale", "spa", "/", None),
    ]),
    ("organisation", "Organisation", "building", "organisation.view", None, [
        ("Assemblées", "spa", "/organisation/assemblees", None),
    ]),
    ("fideles", "Fidèles", "users", "fideles.view", None, [
        ("Référentiel", "spa", "/fideles", None),
        ("Ajouter un fidèle", "spa", "/fideles/nouveau", "fideles.create"),
        ("Corbeille", "spa", "/fideles/corbeille", "fideles.delete"),
        ("Rattachements", "spa", "/fideles/rattachements", None),
        ("Vérifier une carte Alliance ID", "spa", "/fideles/verifier-carte", None),
        ("Doublons", "spa", "/fideles/doublons", "fideles.update"),
        ("Suivi des fidèles (ancienne interface)", "legacy", "suivie", None),
        ("Ancienne interface", "legacy", "membres", None),
    ]),
    ("communaute", "Communauté", "messages-square", "communaute.view", "reseau_social", [
        ("Signalements", "spa", "/communaute/signalements", None),
        ("Publications", "spa", "/communaute/publications", None),
        ("Groupes", "spa", "/communaute/groupes", None),
    ]),
    ("pastorale", "Pastorale", "heart-handshake", "pastorale.view", None, [
        ("Rendez-vous", "spa", "/pastorale/rendez-vous", None),
        ("Disponibilités", "spa", "/pastorale/disponibilites", None),
        ("Prières (modération)", "spa", "/pastorale/prieres", None),
        ("Eden — fiançailles et mariages", "spa", "/pastorale/eden", None),
        ("Mentorat et discipulat", "spa", "/pastorale/mentorat", None),
        ("Validation des plans de lecture", "spa", "/pastorale/plans-lecture", "pastorale.manage"),
        ("Accompagnement (ancienne interface)", "legacy", "pastorale_index", None),
        ("Rendez-vous (ancienne interface)", "legacy", "pastorale_rdv", None),
        ("Visites (ancienne interface)", "legacy", "pastorale_visites", None),
        ("Permanences (ancienne interface)", "legacy", "pastorale_permanences", None),
        ("Signalements de besoins (ancienne interface)", "legacy", "problemreport_list", None),
    ]),
    ("evenements", "Événements", "calendar-days", "evenements.view", None, [
        ("Agenda", "spa", "/evenements", None),
        ("Nouvel événement", "spa", "/evenements/nouveau", "evenements.create"),
        ("Salons de prière", "spa", "/evenements/salons", None),
        ("Billetterie", "spa", "/evenements/billetterie", None),
        ("Ancienne interface", "legacy", "event-calend", None),
    ]),
    ("mediatheque", "Médiathèque", "library", "mediatheque.view", None, [
        ("Contenus", "spa", "/mediatheque", None),
        ("Bible : éditions et versets du jour", "spa", "/mediatheque/bible", None),
        ("Plans de lecture", "spa", "/mediatheque/plans", None),
        ("Prédications intelligentes", "spa", "/mediatheque/predications", None),
    ]),
    ("formation", "Formation", "graduation-cap", "formation.view", None, [
        ("Parcours et sessions", "spa", "/formations", None),
        ("Alliance Academy", "spa", "/formations/academy", None),
        ("Quiz bibliques", "spa", "/formations/quiz", None),
        ("Alliance Kids", "spa", "/formations/kids", None),
        ("Ancienne interface", "legacy", "formations_index", None),
    ]),
    ("communication", "Communication", "megaphone", "communication.view", None, [
        ("Connais ton Église", "spa", "/communication/eglise", None),
        ("Pages du portail", "spa", "/communication/pages", None),
        ("Paramètres du portail", "spa", "/communication/parametres", None),
    ]),
    ("solidarite", "Solidarité", "hand-heart", "solidarite.view", None, [
        ("Demandes d'aide", "spa", "/solidarite", None),
        ("Bénévolat", "spa", "/solidarite/benevolat", None),
    ]),
    ("emploi_business", "Emploi et Business", "briefcase", "emploi_business.view", None, [
        ("Offres d'emploi", "spa", "/emploi/offres", None),
        ("Annuaire Business", "spa", "/emploi/annuaire", None),
        ("Compétences et activités", "spa", "/emploi/competences", None),
    ]),
    ("finances", "Finances", "wallet", "finances.view", None, [
        ("Campagnes", "spa", "/finances/campagnes", None),
        ("Dons", "spa", "/finances/dons", None),
    ]),
    ("ia", "Intelligence artificielle", "sparkles", "ia.view", None, [
        ("Copilote", "spa", "/ia/copilote", None),
        ("Consommation", "spa", "/ia/consommation", "ia.manage"),
    ]),
    ("rapports", "Rapports", "bar-chart", "rapports.view", None, [
        ("Activité par assemblée", "spa", "/rapports", None),
    ]),
    ("parametres", "Paramètres", "settings", "parametres.view", None, [
        ("Rôles", "spa", "/parametres/roles", None),
        ("Attributions", "spa", "/parametres/attributions", None),
        ("Fonctionnalités", "spa", "/parametres/fonctionnalites", None),
        ("Application mobile", "spa", "/parametres/mobile", None),
        ("Journal d'audit", "spa", "/parametres/journal", None),
        ("Administration technique", "admin", "admin:index", "parametres.manage"),
    ]),
]


def _reverse(name):
    try:
        return reverse(name)
    except NoReverseMatch:
        return None


def build_navigation(user, grants, flags):
    legacy_ok = is_backoffice_user(user)
    admin_ok = bool(user.is_active and user.is_staff)
    nav = []
    for code, label, icon, perm, flag, entries in MODULES:
        if not grants.has(perm) or (flag and not flags.get(flag)):
            continue
        items = []
        for e_label, kind, target, e_perm in entries:
            if e_perm and not grants.has(e_perm):
                continue
            if kind == "spa":
                items.append({"label": e_label, "kind": kind, "href": target})
            elif (kind == "legacy" and legacy_ok) or (kind == "admin" and admin_ok):
                href = _reverse(target)
                if href:
                    items.append({"label": e_label, "kind": kind, "href": href})
        if items:
            nav.append({"code": code, "label": label, "icon": icon, "items": items})
    return nav
