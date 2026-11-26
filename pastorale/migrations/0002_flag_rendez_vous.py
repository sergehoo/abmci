from django.db import migrations


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="rendez_vous", defaults={
        "label": "Rendez-vous pastoral",
        "description": "Réservation de rendez-vous avec un pasteur (application et portail).",
        "enabled": False,
    })


class Migration(migrations.Migration):
    dependencies = [("pastorale", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
