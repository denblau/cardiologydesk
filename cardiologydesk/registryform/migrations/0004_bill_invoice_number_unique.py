from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("registryform", "0003_number_existing_bills"),
    ]

    operations = [
        migrations.AlterField(
            model_name="bill",
            name="invoice_number",
            field=models.PositiveIntegerField(editable=False, unique=True),
        ),
        migrations.AlterField(
            model_name="historicalbill",
            name="invoice_number",
            field=models.PositiveIntegerField(db_index=True, editable=False),
        ),
    ]
