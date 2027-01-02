from datetime import UTC, datetime

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from ..models import ClinicalMeasurement, Doctor, Investigation, Patient, Room, Visit, VisitNote


class ECGTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.actor = get_user_model().objects.create_user(username="staff")
        cls.patient = Patient.objects.create(first_name="Ana", last_name="Example")
        cls.doctor = Doctor.objects.create(first_name="Ana", last_name="Reporting")
        cls.time = datetime(2026, 5, 1, 9, tzinfo=UTC)
        room = Room.objects.create(name="Room", room_type=Room.RoomType.EXAMINATION)
        cls.visit = Visit.objects.create(patient=cls.patient, room=room, start_time=cls.time)
        cls.study = cls.tracing()

    @classmethod
    def tracing(cls):
        study = Investigation.objects.create(visit=cls.visit, kind="resting_ecg", ordering_doctor=cls.doctor,
                                             reviewer=cls.doctor)
        study.perform(cls.time, cls.doctor)
        return study

    def setUp(self):
        self.client.force_login(self.actor)
        self.list_url = reverse("visit_investigations", args=[self.visit.pk])
        self.url = f"{self.list_url}{self.study.pk}/ecg/"
        self.data = dict(action="draft", previous=0, exam_token=self.exam_token(self.url),
                         rhythm="Synthetic rhythm", heart_rate=70, axis=-5,
                         pr_interval=145, qrs_duration=90, qt_interval=400, st_t="Synthetic ST",
                         reporting_doctor=self.doctor.pk, interpretation="Synthetic text")

    def exam_token(self, url):
        page = self.client.get(url)
        self.assertContains(page, 'name="exam_token"')
        return page.context["form"]["exam_token"].value()

    def test_measurement_conflicts_require_confirmation_of_exact_values(self):
        note = VisitNote.objects.create(visit=self.visit, ecg_interpretation="Original")
        measurement = self.patient.measurements.create(measured_at=self.time.date(), heart_rate=81,
                                                       pr_interval=150, qrs_duration=88, qtc_interval=421)
        data = dict(self.data, measurement=measurement.pk, qtc_interval=415, action="release")
        page = self.client.post(self.url, data)
        self.assertEqual(page.status_code, 200)
        for value in (81, 150, 88, 421):
            self.assertContains(page, f"{value} ")
        self.assertFalse(self.study.ecg_reports.exists())
        data.update(confirm="on", comparison=page.context["form"].comparison)
        changed = self.client.post(self.url, dict(data, heart_rate=72))
        self.assertEqual(changed.status_code, 200)
        self.assertFalse(changed.context["form"]["confirm"].value())
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        report = self.study.ecg_reports.get()
        self.assertEqual(report.measurement, measurement)
        self.assertEqual(report.heart_rate, 70)
        self.assertEqual(ClinicalMeasurement.objects.get().heart_rate, 81)
        note.refresh_from_db()
        self.assertEqual(note.ecg_interpretation, "Original")
        measurement.patient = Patient.objects.create(first_name="Other", last_name="Example")
        with self.assertRaises(ValidationError):
            measurement.full_clean()
        self.client.post(reverse("measurement_delete", args=[measurement.pk]))
        self.assertTrue(ClinicalMeasurement.objects.exists())

    def test_wrong_patient_rejected_blank_intervals_stay_blank(self):
        other = Patient.objects.create(first_name="Other", last_name="Example")
        foreign = other.measurements.create(measured_at=self.time.date())
        self.assertEqual(self.client.post(self.url, dict(self.data, measurement=foreign.pk)).status_code, 200)
        self.assertFalse(self.study.ecg_reports.exists())
        own = self.patient.measurements.create(measured_at=self.time.date(), heart_rate=70, qtc_interval=405)
        self.assertEqual(self.client.post(self.url, dict(self.data, measurement=own.pk)).status_code, 302)
        self.assertIsNone(self.study.ecg_reports.get().qtc_interval)

    def test_existing_external_reference_is_retained(self):
        self.study.release("External reference")
        self.client.post(self.url, dict(self.data, action="release"))
        self.study.refresh_from_db()
        self.assertEqual(self.study.report_reference, "External reference")
        self.assertContains(self.client.get(self.list_url), f"{self.url}{self.study.ecg_reports.get().pk}/")

    def test_cancelled_study_preserves_draft_and_original_exam_details(self):
        self.client.post(self.url, self.data)
        report = self.study.ecg_reports.get()
        self.study.perform(self.time.replace(hour=10))
        self.study.cancel("Unusable")
        self.assertContains(self.client.get(self.list_url), f"{self.url}{report.pk}/")
        self.assertContains(self.client.get(f"{self.url}{report.pk}/"), "12:00")

    def test_encrypted_narratives_including_history(self):
        self.client.post(self.url, dict(self.data, correction_method="Example method"))
        report = self.study.ecg_reports.get()
        for row in (report, report.history.get()):
            with connection.cursor() as cursor:
                cursor.execute(f"SELECT rhythm, correction_method, st_t, interpretation FROM {row._meta.db_table}")
                fields = ("rhythm", "correction_method", "st_t", "interpretation")
                for value, field in zip(cursor.fetchone(), fields, strict=True):
                    self.assertNotIn(getattr(row, field), value)

    def test_release_is_read_only_and_new_draft_keeps_last_release(self):
        response = self.client.post(self.url, dict(self.data, action="release"))
        report = self.study.ecg_reports.get()
        self.assertIsNotNone(report.released_at)
        summary = f"{self.url}{report.pk}/"
        self.assertRedirects(response, summary)
        self.study.refresh_from_db()
        self.assertEqual(self.study.status, "report_available")
        self.assertEqual(self.study.report_reference, str(report))
        self.assertContains(self.client.get(self.list_url), summary)
        self.assertEqual(self.client.post(summary, self.data).status_code, 405)
        self.client.post(self.url, dict(self.data, previous=report.pk, interpretation="Draft correction"))
        page = self.client.get(summary)
        self.assertContains(page, "Synthetic text")
        self.assertNotContains(page, "Draft correction")
        self.assertEqual(self.study.ecg_reports.count(), 2)
        self.assertContains(self.client.get(self.list_url), summary)
        draft = self.study.ecg_reports.first()
        self.client.post(self.url, dict(self.data, previous=draft.pk, action="release", interpretation="Correction"))
        self.assertContains(self.client.get(summary), "Synthetic text")
        self.assertEqual(self.study.ecg_reports.filter(released_at__isnull=False).count(), 2)

    def test_missing_interpretation_and_stale_submissions(self):
        self.client.post(self.url, dict(self.data, action="release", interpretation=" "))
        self.assertFalse(self.study.ecg_reports.exists())
        self.client.post(self.url, self.data)
        self.assertContains(self.client.post(self.url, dict(self.data, action="release")), "Reload")
        self.assertEqual(self.study.ecg_reports.count(), 1)

    def test_changed_exam_time_requires_reload(self):
        self.study.perform(self.time.replace(hour=10), self.doctor)
        self.assertContains(self.client.post(self.url, self.data), "Reload")
        self.assertFalse(self.study.ecg_reports.exists())

    def test_changed_performer_requires_reload(self):
        self.study.perform(self.time, None)
        self.assertContains(self.client.post(self.url, dict(self.data, action="release")), "Reload")
        self.assertFalse(self.study.ecg_reports.exists())

    def test_exam_token_required_and_specific_to_tracing(self):
        missing = self.data.copy()
        del missing["exam_token"]
        self.assertEqual(self.client.post(self.url, missing).status_code, 200)
        other_url = f"{self.list_url}{self.tracing().pk}/ecg/"
        self.assertContains(self.client.post(other_url, self.data), "Reload")
        self.assertFalse(self.study.ecg_reports.exists())

    def test_only_performed_resting_study_and_own_revisions(self):
        self.client.post(self.url, self.data)
        report = self.study.ecg_reports.get()
        other = self.tracing()
        self.assertEqual(self.client.get(f"{self.list_url}{other.pk}/ecg/{report.pk}/").status_code, 404)
        other.cancel("Test")
        self.assertEqual(self.client.get(f"{self.list_url}{other.pk}/ecg/").status_code, 404)
        self.study.kind = "echo"
        self.study.save()
        self.assertEqual(self.client.post(self.url, self.data).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.client.get(f"{self.url}{report.pk}/").status_code, 302)

    def test_draft_per_tracing_without_qtc(self):
        self.assertContains(self.client.get(self.list_url), self.url)
        for study in (self.study, self.tracing()):
            url = f"{self.list_url}{study.pk}/ecg/"
            data = dict(self.data, exam_token=self.exam_token(url))
            self.assertRedirects(self.client.post(url, data), url)
            report = study.ecg_reports.get()
            self.assertIsNone(report.qtc_interval)
            self.assertIsNone(report.released_at)
            self.assertEqual(report.history.get().history_user, self.actor)
            study.refresh_from_db()
            self.assertEqual(study.status, "performed")
        self.assertFalse(VisitNote.objects.exists())
        self.assertFalse(ClinicalMeasurement.objects.exists())
