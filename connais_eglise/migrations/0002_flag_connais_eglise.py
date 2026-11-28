from django.db import migrations


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="connais_eglise", defaults={
        "label": "Connais ton Église",
        "description": "Présentation officielle de l'ABMCI (histoire, doctrine, dirigeants, ministères…) dans "
                       "l'application et sur le portail, accessible sans compte. À activer une fois les contenus "
                       "validés et publiés.",
        "enabled": False})


class Migration(migrations.Migration):
    dependencies = [("connais_eglise", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
