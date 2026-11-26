from django.db import migrations

FLAGS = [
    ("parcours", "Parcours spirituel", "Plans de lecture biblique, rappels et suivi privé."),
    ("journal", "Journal spirituel", "Notes personnelles privées (méditations, prières, versets)."),
    ("salons_priere", "Salons de prière", "Rencontres d'intercession programmées."),
]


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    for code, label, description in FLAGS:
        FeatureFlag.objects.get_or_create(code=code, defaults={"label": label, "description": description,
                                                               "enabled": False})


class Migration(migrations.Migration):
    dependencies = [("spiritualite", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
