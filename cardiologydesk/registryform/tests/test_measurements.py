from datetime import date

from django.db import connection
from django.test import TestCase

from ..forms import ClinicalMeasurementForm
from ..models import (
    ClinicalMeasurement,
    Patient,
)


class ClinicalMeasurementModelTest(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(
            first_name="Test", last_name="Patient", date_of_birth=None
        )
        self.patient2 = Patient.objects.create(
            first_name="Test2", last_name="Patient2", date_of_birth=None
        )

    def test_sequence_auto_assigned_on_first_save(self):
        m1 = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-01"
        )
        m2 = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-02"
        )
        self.assertEqual(m1.sequence, 1)
        self.assertEqual(m2.sequence, 2)

    def test_sequence_unique_per_patient(self):
        m1 = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-01"
        )
        m2 = ClinicalMeasurement.objects.create(
            patient=self.patient2, measured_at="2026-01-01"
        )
        self.assertEqual(m1.sequence, 1)
        self.assertEqual(m2.sequence, 1)

    def test_new_measurement_after_deletion_does_not_collide(self):
        # Regression for #49: count + 1 reused an existing sequence.
        m1, m2, m3 = (
            ClinicalMeasurement.objects.create(
                patient=self.patient, measured_at=f"2026-01-0{day}"
            )
            for day in (1, 2, 3)
        )
        m2.delete()
        m4 = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-04"
        )
        self.assertEqual(m4.sequence, 4)

    def test_form_previews_next_sequence_after_deletion(self):
        for day in (1, 2, 3):
            ClinicalMeasurement.objects.create(
                patient=self.patient, measured_at=f"2026-01-0{day}"
            )
        ClinicalMeasurement.objects.get(patient=self.patient, sequence=2).delete()
        form = ClinicalMeasurementForm(initial={"patient": self.patient.pk})
        self.assertEqual(form.next_sequence, 4)

    def test_computed_bmi_returns_correct_value(self):
        m = ClinicalMeasurement.objects.create(
            patient=self.patient,
            measured_at="2026-01-01",
            weight_kg=80,
            height_cm=180,
        )
        self.assertEqual(m.computed_bmi, 24.7)

    def test_computed_bmi_returns_none_when_fields_missing(self):
        m1 = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-01", weight_kg=80
        )
        m2 = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-02", height_cm=180
        )
        self.assertIsNone(m1.computed_bmi)
        self.assertIsNone(m2.computed_bmi)

    def test_string_representation(self):
        m = ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-06-01"
        )
        self.assertIn("Measurement #1", str(m))
        self.assertIn("Test Patient", str(m))
        self.assertIn("2026-06-01", str(m))


class ClinicalMeasurementViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="clinician2", password="pass1234")
        self.patient = Patient.objects.create(
            first_name="Meas", last_name="Patient", date_of_birth=None
        )
        self.measurement = ClinicalMeasurement.objects.create(
            patient=self.patient,
            measured_at="2026-01-15",
            systolic_bp=120,
            diastolic_bp=80,
            heart_rate=72,
        )

    def _login(self):
        self.client.login(username="clinician2", password="pass1234")

    def test_trends_on_both_pages(self):
        self._login()
        other = Patient.objects.create(first_name="Other", last_name="Patient")
        ClinicalMeasurement.objects.create(patient=other, measured_at="2026-01-15", heart_rate=99)
        for suffix in ("", "measurements/"):
            response = self.client.get(f"/patient/{self.patient.pk}/{suffix}")
            self.assertContains(response, 'id="trend-data"', count=1)
            rows = response.context["trends"]["rows"]
            self.assertEqual([row["heart_rate"] for row in rows], [72])
            self.assertNotIn("notes", rows[0])
            self.assertNotIn("patient", rows[0])

    def test_empty_trends(self):
        self._login()
        self.measurement.delete()
        response = self.client.get(f"/patient/{self.patient.pk}/measurements/")
        self.assertEqual(response.context["trends"]["rows"], [])
        self.assertContains(response, 'id="trend-empty"')

    def test_trends_preserve_gaps_and_same_day_order(self):
        self._login()
        ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-14", heart_rate=60, ldl_cholesterol="2.55"
        )
        ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-14", weight_kg=80, height_cm=200
        )
        response = self.client.get(f"/patient/{self.patient.pk}/")
        rows = response.context["trends"]["rows"]
        self.assertEqual([row["heart_rate"] for row in rows], [60, None, 72])
        self.assertEqual([row["computed_bmi"] for row in rows], [None, 20, None])
        self.assertEqual(rows[0]["ldl_cholesterol"], 2.55)
        self.assertEqual(response.context["latest_measurement"], self.measurement)

    def test_new_measurement_from_the_menu_offers_a_patient_picker(self):
        self._login()
        response = self.client.get("/measurement/new/")
        self.assertContains(response, 'id="patient-search"')
        self.assertContains(response, f'data-pk="{self.patient.pk}"')
        response = self.client.post("/measurement/new/", {
            "patient": self.patient.pk, "measured_at": "2026-02-01", "heart_rate": 70,
        })
        self.assertRedirects(response, f"/patient/{self.patient.pk}/measurements/")

    def test_new_measurement_for_a_patient_names_them(self):
        self._login()
        response = self.client.get(f"/measurement/new/?patient={self.patient.pk}")
        self.assertNotContains(response, 'id="patient-search"')
        self.assertContains(response, "Meas Patient")

    def test_measurement_list_requires_login(self):
        response = self.client.get(f"/patient/{self.patient.pk}/measurements/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_measurement_list_shows_measurements_for_patient(self):
        self._login()
        response = self.client.get(f"/patient/{self.patient.pk}/measurements/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "1")
        self.assertContains(response, "Meas")

    def test_measurement_create_get(self):
        self._login()
        response = self.client.get(f"/measurement/new/?patient={self.patient.pk}")
        self.assertEqual(response.status_code, 200)

    def test_measurement_create_post(self):
        self._login()
        response = self.client.post(
            "/measurement/new/",
            {
                "patient": self.patient.pk,
                "measured_at": "2026-02-01",
                "systolic_bp": 130,
                "diastolic_bp": 85,
                "heart_rate": 75,
            },
            follow=True,
        )
        self.assertRedirects(response, f"/patient/{self.patient.pk}/measurements/")
        self.assertContains(response, "Measurement saved successfully.")
        self.assertTrue(
            ClinicalMeasurement.objects.filter(
                patient=self.patient, systolic_bp=130
            ).exists()
        )

    def test_measurement_edit_get(self):
        self._login()
        response = self.client.get(f"/measurement/edit/{self.measurement.pk}/")
        self.assertEqual(response.status_code, 200)

    def test_measurement_edit_post(self):
        self._login()
        response = self.client.post(
            f"/measurement/edit/{self.measurement.pk}/",
            {
                "patient": self.patient.pk,
                "measured_at": "2026-01-15",
                "systolic_bp": 125,
                "diastolic_bp": 82,
                "heart_rate": 70,
            },
            follow=True,
        )
        self.assertRedirects(response, f"/patient/{self.patient.pk}/measurements/")
        self.assertContains(response, "Measurement updated successfully.")
        self.measurement.refresh_from_db()
        self.assertEqual(self.measurement.systolic_bp, 125)

    def test_measurement_delete_post(self):
        self._login()
        response = self.client.post(
            f"/measurement/delete/{self.measurement.pk}/",
            follow=True,
        )
        self.assertRedirects(response, f"/patient/{self.patient.pk}/measurements/")
        self.assertContains(response, "Measurement deleted successfully.")
        self.assertFalse(
            ClinicalMeasurement.objects.filter(pk=self.measurement.pk).exists()
        )

    def test_patient_page_includes_measurements_tab(self):
        self._login()
        response = self.client.get(f"/patient/{self.patient.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/patient/{self.patient.pk}/measurements/")


class MeasurementNotesEncryptionTests(TestCase):
    """ClinicalMeasurement.notes is PHI and must be stored encrypted (#50)."""

    def _raw_notes(self, table, pk_col, pk):
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT notes FROM {table} WHERE {pk_col} = %s", [pk])
            return cursor.fetchone()[0]

    def test_notes_stored_as_ciphertext(self):
        patient = Patient.objects.create(first_name="Enc", last_name="Rypt")
        m = ClinicalMeasurement.objects.create(
            patient=patient, measured_at=date(2026, 4, 1), notes="Palpitations at night"
        )
        raw = self._raw_notes("registryform_clinicalmeasurement", "id", m.pk)
        self.assertNotIn("Palpitations", raw)
        m.refresh_from_db()
        self.assertEqual(m.notes, "Palpitations at night")

    def test_history_notes_stored_as_ciphertext(self):
        patient = Patient.objects.create(first_name="Enc", last_name="Hist")
        m = ClinicalMeasurement.objects.create(
            patient=patient, measured_at=date(2026, 4, 1), notes="Syncope episode"
        )
        h = m.history.get()
        raw = self._raw_notes(
            "registryform_historicalclinicalmeasurement", "history_id", h.history_id
        )
        self.assertNotIn("Syncope", raw)
        self.assertEqual(h.notes, "Syncope episode")
