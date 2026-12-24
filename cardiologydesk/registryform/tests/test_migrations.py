from datetime import date, datetime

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


class RenameLegacyFieldsMigrationTests(TransactionTestCase):
    """Migration 0012 renames columns without touching the data (#95)."""

    migrate_from = ("registryform", "0011_strings_not_null")
    migrate_to = ("registryform", "0012_rename_legacy_fields")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        apps = executor.loader.project_state([self.migrate_from]).apps
        Patient = apps.get_model("registryform", "Patient")
        Doctor = apps.get_model("registryform", "Doctor")
        Room = apps.get_model("registryform", "Room")
        Visit = apps.get_model("registryform", "Visit")
        self.start = timezone.make_aware(datetime(2026, 3, 2, 9, 30))
        patient = Patient.objects.create(
            firstname="Ana", lastname="Pop", dateofbirth=date(1960, 5, 17), medicalhistory="Atrial fibrillation"
        )
        doctor = Doctor.objects.create(firstname="Ion", lastname="Rusu")
        room = Room.objects.create(name="101")
        visit = Visit.objects.create(patientnumber=patient, doctor=doctor, room=room, visitdatetime=self.start)
        apps.get_model("registryform", "HistoricalPatient").objects.create(
            id=patient.pk, firstname="Ana", lastname="Pop", dateofbirth=date(1960, 5, 17),
            medicalhistory="Atrial fibrillation", registration_date=patient.registration_date,
            history_date=self.start, history_type="+",
        )
        self.ids = {"patient": patient.pk, "doctor": doctor.pk, "visit": visit.pk}

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_values_survive_under_new_names(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([self.migrate_to])
        apps = executor.loader.project_state([self.migrate_to]).apps

        patient = apps.get_model("registryform", "Patient").objects.get(pk=self.ids["patient"])
        self.assertEqual((patient.first_name, patient.last_name), ("Ana", "Pop"))
        # Encrypted fields: renamed columns still decrypt with the same key.
        self.assertEqual(patient.date_of_birth, date(1960, 5, 17))
        self.assertEqual(patient.medical_history, "Atrial fibrillation")

        history = apps.get_model("registryform", "HistoricalPatient").objects.get(id=self.ids["patient"])
        self.assertEqual((history.first_name, history.date_of_birth), ("Ana", date(1960, 5, 17)))

        doctor = apps.get_model("registryform", "Doctor").objects.get(pk=self.ids["doctor"])
        self.assertEqual((doctor.first_name, doctor.last_name), ("Ion", "Rusu"))

        visit = apps.get_model("registryform", "Visit").objects.get(pk=self.ids["visit"])
        self.assertEqual(visit.patient_id, self.ids["patient"])
        self.assertEqual(visit.start_time, self.start)
        self.assertIsNotNone(visit.created_at)


class PatientDemographicsMigrationTests(TransactionTestCase):
    migrate_from = ("registryform", "0013_alter_auditlog_action")
    migrate_to = ("registryform", "0014_historicalpatient_address_and_more")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        apps = executor.loader.project_state([self.migrate_from]).apps
        patient = apps.get_model("registryform", "Patient").objects.create(
            first_name="Ana", last_name="Pop", date_of_birth=date(1960, 5, 17), medical_history="History",
        )
        self.patient_id = patient.pk
        apps.get_model("registryform", "HistoricalPatient").objects.create(
            id=patient.pk, first_name=patient.first_name, last_name=patient.last_name,
            date_of_birth=patient.date_of_birth, medical_history=patient.medical_history,
            registration_date=patient.registration_date, history_date=timezone.now(), history_type="+",
        )

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_existing_patient_and_history_are_preserved(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        apps = executor.loader.project_state([self.migrate_to]).apps
        for model in ("Patient", "HistoricalPatient"):
            patient = apps.get_model("registryform", model).objects.get(id=self.patient_id)
            self.assertEqual(patient.date_of_birth, date(1960, 5, 17))
            self.assertEqual(patient.medical_history, "History")
            self.assertIsNone(patient.cnp)
            self.assertIsNone(patient.cnas_insured)
            self.assertEqual(patient.sex, "")


class VisitReasonMigrationTests(TransactionTestCase):
    """Migration 0021 renames Visit.details to reason, keeping the text (#62)."""

    migrate_from = ("registryform", "0020_seed_diagnosis_codes")
    migrate_to = ("registryform", "0021_visit_notes")

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        apps = executor.loader.project_state([self.migrate_from]).apps
        start = timezone.make_aware(datetime(2026, 3, 2, 9, 30))
        patient = apps.get_model("registryform", "Patient").objects.create(first_name="Ana", last_name="Pop")
        room = apps.get_model("registryform", "Room").objects.create(name="101")
        visit = apps.get_model("registryform", "Visit").objects.create(
            patient=patient, room=room, start_time=start, details="Chest pain on exertion",
        )
        apps.get_model("registryform", "HistoricalVisit").objects.create(
            id=visit.pk, patient_id=patient.pk, room_id=room.pk, start_time=start, duration=30,
            status="scheduled", created_at=visit.created_at, details="Chest pain on exertion",
            history_date=start, history_type="+",
        )
        self.visit_id = visit.pk

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_details_survive_as_reason(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([self.migrate_to])
        apps = executor.loader.project_state([self.migrate_to]).apps
        visit = apps.get_model("registryform", "Visit").objects.get(pk=self.visit_id)
        self.assertEqual(visit.reason, "Chest pain on exertion")
        history = apps.get_model("registryform", "HistoricalVisit").objects.get(id=self.visit_id)
        self.assertEqual(history.reason, "Chest pain on exertion")


class RecallBackfillTests(TransactionTestCase):
    migrate_from = ("registryform", "0024_clinic_profile")
    migrate_to = ("registryform", "0025_follow_up_recalls")

    def setUp(self):
        executor = MigrationExecutor(connection)
        self.addCleanup(self.restore_schema)
        executor.migrate([self.migrate_from])
        apps = executor.loader.project_state([self.migrate_from]).apps
        patient = apps.get_model("registryform", "Patient").objects.create(first_name="Ana", last_name="Example")
        room = apps.get_model("registryform", "Room").objects.create(name="Example")
        for day, due_on in ((1, date(2026, 7, 1)), (2, None)):
            visit = apps.get_model("registryform", "Visit").objects.create(
                patient=patient, room=room, start_time=timezone.make_aware(datetime(2026, 6, day, 10)),
            )
            note = apps.get_model("registryform", "VisitNote").objects.create(visit=visit, follow_up_date=due_on)
            if due_on:
                self.dated_note_id = note.pk

    def restore_schema(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def test_backfills_dated_notes_with_history_and_no_inferred_bookings(self):
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        apps = executor.loader.project_state([self.migrate_to]).apps
        recall = apps.get_model("registryform", "Recall").objects.get()
        self.assertEqual((recall.note_id, recall.due_on, recall.state), (self.dated_note_id, date(2026, 7, 1), "open"))
        self.assertIsNone(recall.created_by_id)
        self.assertEqual(apps.get_model("registryform", "HistoricalRecall").objects.get().id, recall.pk)
        self.assertFalse(apps.get_model("registryform", "Visit").objects.filter(recall__isnull=False).exists())
