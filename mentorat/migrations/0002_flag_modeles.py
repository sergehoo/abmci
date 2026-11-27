from django.db import migrations

# Modèles d'étapes proposés, importés désactivés : la pastorale les relit, les adapte et les active en console.
MODELES = [
    ("bapteme", "Préparation au baptême", [
        ("Témoignage de conversion", "Raconter à son mentor comment on a rencontré Jésus-Christ."),
        ("La repentance et la foi", "Marc 1:15 ; Actes 2:38."),
        ("Le sens du baptême", "Romains 6:3-4 : ensevelis avec Christ par le baptême, pour marcher en nouveauté de vie."),
        ("Vivre en disciple", "Prière, lecture de la Bible et communion fraternelle (Actes 2:42)."),
        ("Entretien avec le pasteur", "Le pasteur de l'assemblée valide la préparation."),
        ("Inscription à la cérémonie de baptême", "Date et modalités communiquées par l'assemblée."),
    ]),
    ("discipulat", "Premiers pas de disciple", [
        ("L'assurance du salut", "Jean 3:16 ; Éphésiens 2:8-9."),
        ("La prière", "Matthieu 6:9-13 : la prière enseignée par Jésus."),
        ("La lecture de la Bible", "Psaumes 119:105 : « Ta parole est une lampe à mes pieds »."),
        ("L'Église et la communion fraternelle", "Actes 2:42 ; Hébreux 10:25."),
        ("Témoigner de sa foi", "Matthieu 28:19-20."),
    ]),
]


def creer(apps, schema_editor):
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    ModeleParcours = apps.get_model("mentorat", "ModeleParcours")
    FeatureFlag.objects.get_or_create(code="mentorat", defaults={
        "label": "Mentorat et discipulat", "description": "Mentors, demandes d'accompagnement, parcours et objectifs.", "enabled": False})
    for type_, titre, etapes in MODELES:
        ModeleParcours.objects.get_or_create(type=type_, titre=titre, eglise=None, defaults={
            "etapes": [{"titre": t, "description": d} for t, d in etapes], "actif": False})


class Migration(migrations.Migration):
    dependencies = [("mentorat", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
