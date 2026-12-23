from datetime import date, datetime

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import Allergy, AuditLog, ClinicProfile, Diagnosis, DiagnosisCode, Doctor, Patient, Room, Visit, VisitNote


class MedicalLetterTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="reception")
        patient = Patient.objects.create(first_name="Ana", last_name="Exemplu", date_of_birth=date(1974, 12, 15))
        booked_doctor = Doctor.objects.create(first_name="Ion", last_name="Programat")
        cls.issuer = Doctor.objects.create(
            first_name="Elena", last_name="Emitent", professional_title="Medic primar", stamp_code="0012",
        )
        room = Room.objects.create(name="Cabinet", room_type=Room.RoomType.EXAMINATION)
        cls.visit = Visit.objects.create(
            patient=patient, doctor=booked_doctor, room=room, reason="Saved visit reason",
            start_time=datetime.fromisoformat("2026-06-12T09:30+03:00"),
        )
        cls.note = VisitNote.objects.create(
            visit=cls.visit, history_of_present_illness="Saved history",
            physical_examination="Saved examination", ecg_interpretation="Saved ECG",
            assessment="Saved assessment", plan="Saved recommendations\nSecond line",
            follow_up_date=date(2026, 7, 15),
        )
        cls.clinic = ClinicProfile.objects.create(display_name="Clinica Exemplu", practice_address="Strada Test 1")
        code = DiagnosisCode.objects.create(code="Z99.9", name_en="Linked diagnosis", name_ro="Diagnostic asociat")
        Diagnosis.objects.create(patient=patient, code=code, visit=cls.visit)
        unrelated = DiagnosisCode.objects.create(code="Z99.8", name_en="Unlinked diagnosis")
        Diagnosis.objects.create(patient=patient, code=unrelated)

    def setUp(self):
        self.client.force_login(self.user)
        self.url = f"/visit/{self.visit.pk}/medical-letter/"

    def generate(self, **fields):
        return self.client.post(self.url, {"issuer": self.issuer.pk, **fields})

    def test_generates_letter_using_saved_visit_data_and_selected_issuer(self):
        response = self.generate(plan="Ignore submitted text")
        for text in (
            "Medical letter", "Ana Exemplu", "1974-12-15", "2026-06-12", "Clinica Exemplu", "Strada Test 1",
            "Elena Emitent", "Medic primar", "0012", "Signature", "Z99.9", "Linked diagnosis", "Saved visit reason",
            "Saved history", "Saved examination", "Saved ECG", "Saved assessment", "Saved recommendations",
            "Second line", "2026-07-15",
        ):
            self.assertContains(response, text)
        for text in ("Ion Programat", "Unlinked diagnosis", "Ignore submitted text"):
            self.assertNotContains(response, text)
        self.note.refresh_from_db()
        self.assertEqual(self.note.plan, "Saved recommendations\nSecond line")
        self.assertEqual(self.note.history.count(), 1)

    def test_patient_allergy_warning_is_shown_on_setup_and_letter(self):
        Allergy.objects.create(patient=self.visit.patient, substance="Penicillin", reaction="Synthetic reaction")
        other_patient = Patient.objects.create(first_name="Other", last_name="Example")
        Allergy.objects.create(patient=other_patient, substance="Unrelated allergy")
        for response in (self.client.get(self.url), self.generate()):
            self.assertContains(response, "Allergies:")
            self.assertContains(response, "Penicillin")
            self.assertContains(response, "Synthetic reaction")
            self.assertNotContains(response, "Unrelated allergy")

    def test_generation_is_audited_without_document_content(self):
        self.assertEqual(self.generate().status_code, 200)
        log = AuditLog.objects.get(user=self.user, action="POST", status_code=200)
        self.assertEqual(log.path, self.url)

    def test_anonymous_cannot_open_or_generate_letter(self):
        self.client.logout()
        for response in (self.client.get(self.url), self.generate()):
            self.assertEqual(response.status_code, 302)
            self.assertNotContains(response, "Ana Exemplu", status_code=302)

    def test_missing_visit_returns_not_found(self):
        self.assertEqual(self.client.post("/visit/999999/medical-letter/", {"issuer": self.issuer.pk}).status_code, 404)

    def test_opening_setup_does_not_generate_a_letter_or_preselect_a_doctor(self):
        response = self.client.get(self.url, {"issuer": self.issuer.pk})
        self.assertContains(response, "Generate print preview")
        self.assertNotContains(response, "Saved recommendations")
        self.assertIsNone(response.context["form"]["issuer"].value())

    def test_missing_or_unknown_issuer_does_not_generate_letter(self):
        for value in ("", "999999"):
            with self.subTest(value=value):
                response = self.generate(issuer=value)
                self.assertContains(response, "Generate print preview", status_code=400)
                self.assertNotContains(response, "Saved recommendations", status_code=400)
                self.assertIn("issuer", response.context["form"].errors)

    def test_missing_clinic_profile_disables_generation(self):
        self.clinic.delete()
        self.assertContains(self.client.get(self.url), "Configure the clinic profile in admin.")
        self.assertNotContains(self.client.get(self.url), "Generate print preview")
        self.assertContains(self.generate(), "Configure the clinic profile in admin.", status_code=409)

    def test_missing_saved_note_disables_generation(self):
        self.note.delete()
        self.assertContains(self.generate(), "Save the consultation notes before generating a letter.", status_code=409)
        self.assertFalse(VisitNote.objects.filter(visit=self.visit).exists())

    def test_generated_response_is_not_cacheable(self):
        response = self.generate()
        self.assertEqual(response.status_code, 200)
        for directive in ("private", "no-store"):
            self.assertIn(directive, response["Cache-Control"])

    @override_settings(LANGUAGE_CODE="ro")
    def test_romanian_labels_and_diagnoses(self):
        response = self.generate()
        self.assertContains(response, "Scrisoare medicală")
        self.assertContains(response, "Diagnostic asociat")
        self.assertContains(response, "Cod de parafă")

    def test_notes_link_to_letter_setup(self):
        response = self.client.get(reverse("visit_notes", args=[self.visit.pk]))
        self.assertContains(response, f'href="{self.url}"')
