"""Attribue un Alliance ID à chaque compte existant (aucune donnée existante modifiée)."""
from django.conf import settings
from django.db import migrations


def attribuer(apps, schema_editor):
    app_label, model = settings.AUTH_USER_MODEL.split(".")
    User = apps.get_model(app_label, model)
    AllianceId = apps.get_model("alliance_id", "AllianceId")
    existants = set(AllianceId.objects.values_list("user_id", flat=True))
    nouveaux = [AllianceId(user_id=pk, numero=f"ALC-{pk:09d}")
                for pk in User.objects.values_list("pk", flat=True).iterator() if pk not in existants]
    AllianceId.objects.bulk_create(nouveaux, batch_size=500, ignore_conflicts=True)


class Migration(migrations.Migration):
    dependencies = [
        ("alliance_id", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [migrations.RunPython(attribuer, migrations.RunPython.noop)]
