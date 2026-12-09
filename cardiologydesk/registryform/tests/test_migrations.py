
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone
from encrypted_model_fields.fields import decrypt_str


class NullStringFieldsMigrationTests(TransactionTestCase):
    """Migrations 0010/0011 turn NULLs into values before NOT NULL (#91)."""

    migrate_from = ("registryform", "0009_visit_status")
    migrate_to = ("registryform", "0011_strings_not_null")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        apps = executor.loader.project_state([self.migrate_from]).apps
        now = timezone.now()
        self.room = apps.get_model("registryform", "Room").objects.create(name="101", location=None)
        self.doctor = apps.get_model("registryform", "Doctor").objects.create(
            firstname="Ana", lastname="Pop", specialization=None
        )
        apps.get_model("registryform", "HistoricalRoom").objects.create(
            id=self.room.pk, name="101", location=None, room_type="examination",
            history_date=now, history_type="+",
        )
        apps.get_model("registryform", "HistoricalDoctor").objects.create(
            id=self.doctor.pk, firstname="Ana", lastname="Pop", specialization=None,
            history_date=now, history_type="+",
        )

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_nulls_filled_in_tables_and_history(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([self.migrate_to])
        apps = executor.loader.project_state([self.migrate_to]).apps
        for model_name, field, expected in (
            ("Room", "location", ""),
            ("HistoricalRoom", "location", ""),
            ("Doctor", "specialization", "General"),
            ("HistoricalDoctor", "specialization", "General"),
        ):
            with self.subTest(model=model_name):
                values = apps.get_model("registryform", model_name).objects.values_list(field, flat=True)
                self.assertEqual(list(values), [expected])


class MeasurementNotesMigrationTests(TransactionTestCase):
    """Existing plaintext notes are encrypted by migration 0007 (#50)."""

    migrate_from = ("registryform", "0006_encrypt_measurement_notes")
    migrate_to = ("registryform", "0007_encrypt_existing_measurement_notes")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO registryform_patient (firstname, lastname, registration_date)"
                " VALUES ('Old', 'Row', %s) RETURNING id",
                [timezone.now()],
            )
            # RETURNING rather than cursor.lastrowid, which is SQLite-only.
            patient_id = cursor.fetchone()[0]
            # Simulate rows written before the field was encrypted.
            cursor.execute(
                "INSERT INTO registryform_clinicalmeasurement"
                " (patient_id, measured_at, sequence, notes) VALUES (%s, %s, 1, %s) RETURNING id",
                [patient_id, "2026-01-01", "Legacy plaintext note"],
            )
            self.measurement_id = cursor.fetchone()[0]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_existing_notes_encrypted_and_still_readable(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([self.migrate_to])
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT notes FROM registryform_clinicalmeasurement WHERE id = %s",
                [self.measurement_id],
            )
            raw = cursor.fetchone()[0]
        self.assertNotIn("Legacy", raw)
        self.assertEqual(decrypt_str(raw), "Legacy plaintext note")
        # Read through the model as it was at 0007, not the current one.
        apps = executor.loader.project_state([self.migrate_to]).apps
        Measurement = apps.get_model("registryform", "ClinicalMeasurement")
        self.assertEqual(
            Measurement.objects.get(pk=self.measurement_id).notes,
            "Legacy plaintext note",
        )
