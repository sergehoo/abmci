from django.db import migrations


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="benevolat", defaults={
        "label": "Bénévolat", "description": "Missions bénévoles, engagements et mobilisation.", "enabled": False})


class Migration(migrations.Migration):
    dependencies = [("benevolat", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
