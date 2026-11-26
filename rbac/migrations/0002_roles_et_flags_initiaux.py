"""Rôles d'administration du cahier des charges (§9) et feature flags des modules à venir (§14).

Paramétrage modifiable ensuite dans « Paramètres » ; aucun rôle n'est attribué automatiquement :
les comptes staff gardent leur accès actuel tant que RBAC_LEGACY_STAFF_FALLBACK est actif."""
from django.db import migrations

ROLES = [
    # code, nom, portée, permissions (motifs « module.* » acceptés), description
    ("super_admin", "Super administrateur", "national",
     ["parametres.*", "dashboard.view"],
     "Configuration technique. Ne confère aucun accès pastoral ni financier."),
    ("admin_national", "Administrateur national", "national",
     ["dashboard.view", "organisation.*", "fideles.*", "communaute.*", "evenements.*", "mediatheque.*",
      "formation.*", "solidarite.*", "emploi_business.*", "communication.*", "rapports.*",
      "finances.view", "finances.export", "parametres.view"],
     "Supervision nationale autorisée."),
    ("admin_regional", "Administrateur régional", "assemblee",
     ["dashboard.view", "organisation.view", "organisation.update", "fideles.*", "communaute.*", "evenements.*",
      "mediatheque.*", "formation.*", "solidarite.*", "communication.*", "rapports.*", "finances.view"],
     "Une attribution par assemblée de sa région."),
    ("admin_local", "Administrateur local", "assemblee",
     ["dashboard.view", "organisation.view", "fideles.*", "communaute.*", "evenements.*", "mediatheque.*",
      "formation.*", "solidarite.*", "communication.*", "rapports.*", "finances.view"],
     "Administration de l'assemblée affectée."),
    ("secretaire", "Secrétaire", "assemblee",
     ["dashboard.view", "fideles.view", "fideles.create", "fideles.update", "fideles.export",
      "evenements.*", "formation.view", "formation.create", "formation.update",
      "communication.view", "communication.create", "rapports.view"],
     "Administration courante de son assemblée."),
    ("tresorier", "Trésorier", "assemblee",
     ["dashboard.view", "finances.*", "rapports.view", "rapports.export"],
     "Opérations financières autorisées."),
    ("pasteur", "Pasteur", "assemblee",
     ["dashboard.view", "pastorale.*", "fideles.view", "evenements.view", "formation.view", "rapports.view"],
     "Accompagnement pastoral autorisé (accès confidentiel)."),
    ("moderateur", "Modérateur", "assemblee",
     ["dashboard.view", "communaute.view", "communaute.update", "communaute.delete", "communaute.manage"],
     "Contenus et signalements autorisés."),
    ("responsable_groupe", "Responsable de groupe", "assemblee",
     ["dashboard.view", "communaute.view", "communaute.update"],
     "Groupes affectés."),
]

FLAGS = [
    ("reseau_social", "Réseau social (fil d'actualité)"),
    ("prieres", "Mur de prières"),
    ("messagerie", "Messagerie"),
    ("stories", "Stories"),
    ("directs", "Directs et replays"),
    ("academy", "Alliance Academy"),
    ("business", "Alliance Business"),
    ("emploi", "Alliance Emploi"),
    ("solidarite", "Alliance Solidarité"),
    ("ia", "Intelligence artificielle"),
    ("kids", "Alliance Kids"),
    ("financement", "Financement participatif"),
]
# Fonctions déjà en production côté mobile : activées pour ne rien retirer aux utilisateurs
DEJA_EN_PRODUCTION = {"prieres"}


def creer(apps, schema_editor):
    from rbac.catalogue import expand

    AccessRole = apps.get_model("rbac", "AccessRole")
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    for code, name, portee, motifs, description in ROLES:
        AccessRole.objects.get_or_create(code=code, defaults={
            "name": name, "portee": portee, "permissions": expand(*motifs), "description": description})
    for code, label in FLAGS:
        FeatureFlag.objects.get_or_create(code=code, defaults={"label": label, "enabled": code in DEJA_EN_PRODUCTION})


class Migration(migrations.Migration):
    dependencies = [("rbac", "0001_initial")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
