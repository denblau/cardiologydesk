from django.db import migrations

from encrypted_model_fields.fields import decrypt_str


def encrypt_notes(apps, schema_editor):
    """Re-save existing plaintext notes so they are stored encrypted (#50).

    EncryptedTextField reads plaintext as-is (decryption fails, the raw value
    is returned) and encrypts on write, so a read + ``update()`` encrypts each
    row. ``update()`` avoids creating history rows or touching ``sequence``.
    History rows are encrypted too: they hold copies of the same notes.
    """
    for model_name, pk_name in (
        ("ClinicalMeasurement", "id"),
        ("HistoricalClinicalMeasurement", "history_id"),
    ):
        Model = apps.get_model("registryform", model_name)
        rows = Model.objects.exclude(notes__isnull=True).values_list(pk_name, "notes")
        for pk, notes in rows.iterator():
            Model.objects.filter(**{pk_name: pk}).update(notes=notes)


def decrypt_notes(apps, schema_editor):
    """Reverse: write plaintext back with raw SQL (the model would re-encrypt)."""
    connection = schema_editor.connection
    for model_name, pk_name in (
        ("ClinicalMeasurement", "id"),
        ("HistoricalClinicalMeasurement", "history_id"),
    ):
        table = connection.ops.quote_name(
            apps.get_model("registryform", model_name)._meta.db_table
        )
        pk_col = connection.ops.quote_name(pk_name)
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT {pk_col}, notes FROM {table} WHERE notes IS NOT NULL"
            )
            for pk, raw in cursor.fetchall():
                try:
                    plain = decrypt_str(raw)
                except Exception:
                    continue  # already plaintext
                cursor.execute(
                    f"UPDATE {table} SET notes = %s WHERE {pk_col} = %s", [plain, pk]
                )


class Migration(migrations.Migration):

    dependencies = [
        ("registryform", "0006_encrypt_measurement_notes"),
    ]

    operations = [
        migrations.RunPython(encrypt_notes, decrypt_notes),
    ]
