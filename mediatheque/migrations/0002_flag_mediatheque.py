from django.db import migrations


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="mediatheque", defaults={
        "label": "Médiathèque",
        "description": "Prédications, enseignements, podcasts et documents (application et portail).",
        "enabled": False,
    })


class Migration(migrations.Migration):
    dependencies = [("mediatheque", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
