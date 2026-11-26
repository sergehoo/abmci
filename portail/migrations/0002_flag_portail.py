from django.db import migrations


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="portail", defaults={
        "label": "Portail web communautaire",
        "description": "Ouvre /portail/ au public (pages, événements publiés, assemblées, formations, Bible).",
        "enabled": False,
    })


class Migration(migrations.Migration):
    dependencies = [("portail", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
