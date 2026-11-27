from django.db import migrations


def creer(apps, schema_editor):
    from quiz.banque_initiale import BADGES, QUESTIONS

    Badge = apps.get_model("quiz", "Badge")
    Question = apps.get_model("quiz", "Question")
    FeatureFlag = apps.get_model("rbac", "FeatureFlag")
    FeatureFlag.objects.get_or_create(code="quiz", defaults={
        "label": "Quiz bibliques", "description": "Quiz du jour, challenges et badges.", "enabled": False})
    for code, nom, description, icone, ordre in BADGES:
        Badge.objects.get_or_create(code=code, defaults={"nom": nom, "description": description, "icone": icone, "ordre": ordre})
    if not Question.objects.exists():
        Question.objects.bulk_create([
            Question(texte=t, choix=c, bonne_reponse=b, explication=e, livre=l, chapitre=ch, verset_debut=v1, verset_fin=v2,
                     niveau=n, theme=th, statut="proposee")
            for t, c, b, e, l, ch, v1, v2, n, th in QUESTIONS])


class Migration(migrations.Migration):
    dependencies = [("quiz", "0001_initial"), ("rbac", "0003_parametres_mobile")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
