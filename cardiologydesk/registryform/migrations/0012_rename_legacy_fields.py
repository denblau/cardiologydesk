"""Rename legacy fields to consistent snake_case names (#95).

RenameField only renames columns: no data is copied or re-encrypted, so the
encrypted Patient fields keep their stored values. Each rename is applied to
the model and to its simple_history model.
"""

from django.db import migrations

RENAMES = {
    "patient": [
        ("firstname", "first_name"),
        ("lastname", "last_name"),
        ("dateofbirth", "date_of_birth"),
        ("medicalhistory", "medical_history"),
    ],
    "doctor": [
        ("firstname", "first_name"),
        ("lastname", "last_name"),
    ],
    "visit": [
        ("patientnumber", "patient"),
        ("visitdatetime", "start_time"),
        ("creationdate", "created_at"),
    ],
}


class Migration(migrations.Migration):
    dependencies = [
        ("registryform", "0011_strings_not_null"),
    ]

    operations = [
        migrations.RenameField(model_name=model_name, old_name=old, new_name=new)
        for model in RENAMES
        for model_name in (model, f"historical{model}")
        for old, new in RENAMES[model]
    ]
