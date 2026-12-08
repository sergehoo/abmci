"""Module « Vision spirituelle » : permissions ajoutées aux rôles existants (aucune retirée).

- Administrateur national : tout le module (thèmes, Parole du jour, référentiel, temps forts nationaux).
- Pasteur : consultation et validation pastorale (effective sur une attribution de portée nationale).
- Administrateurs régional et local : temps forts de leur assemblée (agenda de la Parole du jour)."""
from django.db import migrations

AJOUTS = {
    "admin_national": ["vision.view", "vision.create", "vision.update", "vision.delete", "vision.export",
                       "vision.manage"],
    "pasteur": ["vision.view", "vision.manage"],
    "admin_regional": ["vision.view", "vision.create", "vision.update"],
    "admin_local": ["vision.view", "vision.create", "vision.update"],
}


def ajouter(apps, schema_editor):
    AccessRole = apps.get_model("rbac", "AccessRole")
    for code, permissions in AJOUTS.items():
        role = AccessRole.objects.filter(code=code).first()
        if role:
            role.permissions = sorted(set(role.permissions or []) | set(permissions))
            role.save(update_fields=["permissions"])


def retirer(apps, schema_editor):
    AccessRole = apps.get_model("rbac", "AccessRole")
    for code, permissions in AJOUTS.items():
        role = AccessRole.objects.filter(code=code).first()
        if role:
            role.permissions = sorted(set(role.permissions or []) - set(permissions))
            role.save(update_fields=["permissions"])


class Migration(migrations.Migration):
    dependencies = [("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(ajouter, retirer)]
