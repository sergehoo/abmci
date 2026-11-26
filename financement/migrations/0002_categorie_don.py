from django.db import migrations


def creer(apps, schema_editor):
    DonationCategory = apps.get_model("fidele", "DonationCategory")
    DonationCategory.objects.get_or_create(code="financement-participatif",
                                           defaults={"name": "Financement participatif", "min_amount": 500,
                                                     "max_amount": 10000000})


class Migration(migrations.Migration):
    dependencies = [("financement", "0001_initial"), ("fidele", "0006_donation_campagne")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
