from django.db import migrations


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="billetterie", defaults={
        "label": "Billetterie", "description": "Billets gratuits ou payants des événements (Paystack).", "enabled": False})


class Migration(migrations.Migration):
    dependencies = [("billetterie", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
