from datetime import date, datetime
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from simple_history.admin import SimpleHistoryAdmin

from ..models import (
    Allergy,
    ClinicalMeasurement,
    Diagnosis,
    DiagnosisCode,
    Doctor,
    Patient,
    Room,
    Visit,
    VisitNote,
)

NOTE_DATA = {
    "reason": "Palpitations",
    "history_of_present_illness": "Two weeks of irregular heartbeat.",
    "physical_examination": "Irregular rhythm, no murmurs.",
    "ecg_interpretation": "Atrial fibrillation, 110 bpm.",
    "assessment": "New-onset atrial fibrillation.",
    "plan": "Start anticoagulation, Holter in 2 weeks.",
    "follow_up_date": "2026-06-15",
}


class VisitNoteViewTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="doc", password="pw-12345!")
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Notes")
        self.doctor = Doctor.objects.create(first_name="Ion", last_name="Rusu")
        self.room = Room.objects.create(name="Cabinet N", room_type=Room.RoomType.EXAMINATION)
        self.visit = Visit.objects.create(
            patient=self.patient, doctor=self.doctor, room=self.room, reason="Palpitations",
            start_time=datetime.fromisoformat("2026-06-01T09:30+03:00"), duration=30,
        )
        self.url = reverse("visit_notes", args=[self.visit.pk])

    def post(self, **overrides):
        return self.client.post(self.url, {**NOTE_DATA, **overrides})

    def test_opening_the_page_writes_nothing(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Palpitations")
        self.assertFalse(VisitNote.objects.exists())
        self.assertFalse(ClinicalMeasurement.objects.exists())

    def test_saving_stores_every_section_encrypted(self):
        response = self.post()
        self.assertRedirects(response, self.url)
        note = VisitNote.objects.get(visit=self.visit)
        self.assertEqual(note.ecg_interpretation, "Atrial fibrillation, 110 bpm.")
        self.assertEqual(note.follow_up_date, date(2026, 6, 15))
        self.assertEqual(note.history.count(), 1)
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT assessment, plan FROM {VisitNote._meta.db_table} WHERE id = %s", [note.pk]
            )
            raw = cursor.fetchone()
        self.assertNotIn("atrial fibrillation", " ".join(raw).lower())
        self.assertNotIn("anticoagulation", " ".join(raw).lower())

    def test_saving_again_updates_the_same_note(self):
        self.post()
        self.post(assessment="Paroxysmal atrial fibrillation.")
        self.assertEqual(VisitNote.objects.count(), 1)
        self.assertEqual(self.visit.note.assessment, "Paroxysmal atrial fibrillation.")

    def test_reason_is_saved_on_the_visit(self):
        self.post(reason="Palpitations and dizziness")
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.reason, "Palpitations and dizziness")
        self.assertEqual(self.visit.history.first().reason, "Palpitations and dizziness")

    def test_no_measurement_without_vitals(self):
        self.post()
        self.assertFalse(ClinicalMeasurement.objects.exists())

    def test_vitals_save_one_measurement_for_the_visit(self):
        self.post(**{"vitals-systolic_bp": "150", "vitals-diastolic_bp": "95", "vitals-heart_rate": "110"})
        measurement = ClinicalMeasurement.objects.get()
        self.assertEqual(measurement.visit, self.visit)
        self.assertEqual(measurement.patient, self.patient)
        self.assertEqual(measurement.measured_at, date(2026, 6, 1))
        self.assertEqual(measurement.created_by, self.user)
        self.assertEqual((measurement.systolic_bp, measurement.heart_rate), (150, 110))

        self.post(**{"vitals-systolic_bp": "140", "vitals-diastolic_bp": "90", "vitals-heart_rate": "96"})
        measurement = ClinicalMeasurement.objects.get()
        self.assertEqual(measurement.systolic_bp, 140)
        response = self.client.get(self.url)
        self.assertContains(response, 'value="140"')
        self.assertContains(response, reverse("measurement_edit", args=[measurement.pk]))

    def test_invalid_vitals_save_nothing(self):
        response = self.post(**{"vitals-heart_rate": "-5"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(VisitNote.objects.exists())
        self.assertFalse(ClinicalMeasurement.objects.exists())

    def test_book_follow_up_link(self):
        self.post()
        # Before the follow-up date, so the link keeps it rather than using today.
        with patch("django.utils.timezone.localdate", return_value=date(2026, 6, 1)):
            link = self.client.get(self.url).context["follow_up_url"]
        parts = urlsplit(link)
        self.assertEqual(parts.path, reverse("visit_new"))
        self.assertEqual(parse_qs(parts.query), {
            "recall": [str(VisitNote.objects.get(visit=self.visit).recalls.get().pk)],
            "patient": [str(self.patient.pk)], "doctor": [str(self.doctor.pk)],
            "room": [str(self.room.pk)], "start_time": ["2026-06-15T09:30"],
        })
        form = self.client.get(link).context["form"]
        self.assertEqual(form.initial["doctor"], self.doctor.pk)

    def test_no_follow_up_link_for_archived_patient(self):
        self.post()
        Patient.objects.filter(pk=self.patient.pk).update(is_archived=True)
        response = self.client.get(self.url)
        self.assertIsNone(response.context["follow_up_url"])
        self.assertNotContains(response, "Book follow-up")

    def test_allergy_banner_is_shown(self):
        Allergy.objects.create(patient=self.patient, substance="Penicillin")
        self.assertContains(self.client.get(self.url), "Penicillin")

    def test_diagnosis_added_from_the_notes_page_returns_there(self):
        code = DiagnosisCode.objects.get(code="I48.0")
        page = self.client.get(self.url)
        add_url = f"{reverse('diagnosis_new', args=[self.patient.pk])}?visit={self.visit.pk}&next={self.url}"
        self.assertContains(page, add_url.replace("&", "&amp;"))
        form_page = self.client.get(add_url)
        self.assertContains(form_page, f'name="next" value="{self.url}"')
        response = self.client.post(add_url, {"code": code.pk, "status": "active", "visit": self.visit.pk, "next": self.url})
        self.assertRedirects(response, self.url)
        self.assertContains(self.client.get(self.url), "I48.0")

    def test_diagnosis_form_ignores_next_on_another_site(self):
        code = DiagnosisCode.objects.get(code="I10")
        url = reverse("diagnosis_new", args=[self.patient.pk])
        form_page = self.client.get(url, {"next": "https://example.com/"})
        self.assertEqual(form_page.context["next_url"], "")
        self.assertNotContains(form_page, 'name="next" value="https://example.com/"')
        self.assertEqual(form_page.context["cancel_url"], reverse("diagnosis_list", args=[self.patient.pk]))
        response = self.client.post(url, {"code": code.pk, "status": "active", "next": "https://example.com/"})
        self.assertRedirects(response, reverse("diagnosis_list", args=[self.patient.pk]))

    def test_visit_lists_link_to_notes_and_show_the_assessment(self):
        self.post()
        notes_url = reverse("visit_notes", args=[self.visit.pk])
        for url in (reverse("visit_list"), reverse("patient_visits", args=[self.patient.pk])):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, notes_url)
                self.assertContains(response, "New-onset atrial fibrillation.")
        self.assertContains(self.client.get(reverse("visit_edit", args=[self.visit.pk])), notes_url)

    def test_deleting_the_visit_removes_the_note_but_keeps_the_vitals(self):
        self.post(**{"vitals-heart_rate": "80"})
        self.visit.delete()
        self.assertFalse(VisitNote.objects.exists())
        self.assertIsNone(ClinicalMeasurement.objects.get().visit)

    def test_diagnosis_list_links_visits_to_their_notes(self):
        Diagnosis.objects.create(
            patient=self.patient, code=DiagnosisCode.objects.get(code="I10"), visit=self.visit
        )
        response = self.client.get(reverse("diagnosis_list", args=[self.patient.pk]))
        self.assertContains(response, self.url)

    def test_login_required(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_admin_keeps_history(self):
        self.assertIsInstance(admin.site._registry[VisitNote], SimpleHistoryAdmin)
