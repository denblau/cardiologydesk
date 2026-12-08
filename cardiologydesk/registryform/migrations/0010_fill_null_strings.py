"""Replace NULLs in two CharFields before they become NOT NULL (#91).

Kept separate from the schema change in 0011: PostgreSQL refuses to alter a
table in a transaction that still has pending trigger events from updates.
"""

from django.db import migrations

# (model, field, value for existing NULLs). History tables copy the columns.
FILLS = [
    ("Doctor", "specialization", "General"),
    ("HistoricalDoctor", "specialization", "General"),
    ("Room", "location", ""),
    ("HistoricalRoom", "location", ""),
]


def fill_nulls(apps, schema_editor):
    for model_name, field, value in FILLS:
        model = apps.get_model("registryform", model_name)
        model.objects.filter(**{f"{field}__isnull": True}).update(**{field: value})


class Migration(migrations.Migration):
    dependencies = [
        ("registryform", "0009_visit_status"),
    ]

    operations = [
        migrations.RunPython(fill_nulls, migrations.RunPython.noop),
    ]
