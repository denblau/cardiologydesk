from datetime import datetime

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import translation
from simple_history.admin import SimpleHistoryAdmin

from ..models import Admission, Bed, Diagnosis, DiagnosisCode, Patient, Room, Visit


def make_visit(patient, day=1):
    room, _ = Room.objects.get_or_create(name="Cabinet Dx", room_type="examination")
    return Visit.objects.create(
        patient=patient, room=room,
        start_time=datetime.fromisoformat(f"2026-05-{day:02d}T10:00+03:00"), duration=30,
    )


class DiagnosisCodeTest(TestCase):
    def test_seeded_with_cardiology_codes(self):
        for code in ("I10", "I48.0", "I50.9", "E11.9", "E78.5", "Z95.5"):
            self.assertTrue(DiagnosisCode.objects.filter(code=code).exists(), code)

    def test_name_follows_the_language(self):
        code = DiagnosisCode.objects.get(code="I10")
        with translation.override("ro"):
            self.assertEqual(str(code), "I10 – Hipertensiune arterială esențială (primară)")
        with translation.override("en"):
            self.assertEqual(str(code), "I10 – Essential (primary) hypertension")

    def test_falls_back_to_english(self):
        code = DiagnosisCode.objects.create(code="X99", name_en="Test only")
        with translation.override("ro"):
            self.assertEqual(code.name, "Test only")

    def test_a_used_code_cannot_be_deleted(self):
        patient = Patient.objects.create(first_name="A", last_name="B")
        code = DiagnosisCode.objects.get(code="I10")
        Diagnosis.objects.create(patient=patient, code=code)
        with self.assertRaises(ProtectedError):
            code.delete()

    def test_admin_keeps_history(self):
        self.assertIsInstance(admin.site._registry[DiagnosisCode], SimpleHistoryAdmin)
        self.assertIsInstance(admin.site._registry[Diagnosis], SimpleHistoryAdmin)


class DiagnosisModelTest(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(first_name="Ana", last_name="Dx")
        self.code = DiagnosisCode.objects.get(code="I10")

    def test_encounter_must_be_the_patients(self):
        other_visit = make_visit(Patient.objects.create(first_name="Other", last_name="One"))
        diagnosis = Diagnosis(patient=self.patient, code=self.code, visit=other_visit)
        with self.assertRaises(ValidationError) as ctx:
            diagnosis.full_clean()
        self.assertIn("visit", ctx.exception.message_dict)

    def test_not_both_visit_and_admission(self):
        ward = Room.objects.create(name="Ward Dx", room_type="ward")
        admission = Admission.objects.create(
            patient=self.patient, bed=Bed.objects.create(label="DX-1", room=ward),
            admission_date=datetime.fromisoformat("2026-06-01T10:00+03:00"),
        )
        diagnosis = Diagnosis(
            patient=self.patient, code=self.code, visit=make_visit(self.patient), admission=admission
        )
        with self.assertRaises(ValidationError):
            diagnosis.full_clean()

    def test_no_duplicate_active_problem(self):
        Diagnosis.objects.create(patient=self.patient, code=self.code)
        with self.assertRaises(ValidationError) as ctx:
            Diagnosis(patient=self.patient, code=self.code).full_clean()
        self.assertIn("code", ctx.exception.message_dict)
        # A resolved entry for the same code is fine (e.g. a past episode).
        Diagnosis(patient=self.patient, code=self.code, status=Diagnosis.Status.RESOLVED).full_clean()

    def test_notes_are_encrypted_and_history_is_kept(self):
        diagnosis = Diagnosis.objects.create(patient=self.patient, code=self.code, notes="Secret")
        self.assertEqual(type(Diagnosis._meta.get_field("notes")).__name__, "EncryptedTextField")
        self.assertEqual(diagnosis.history.count(), 1)

    def test_deleting_a_visit_keeps_the_diagnosis(self):
        visit = make_visit(self.patient)
        diagnosis = Diagnosis.objects.create(patient=self.patient, code=self.code, visit=visit)
        visit.delete()
        diagnosis.refresh_from_db()
        self.assertIsNone(diagnosis.visit)


class DiagnosisViewsTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="dx", password="pass1234")
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Dx")
        self.af = DiagnosisCode.objects.get(code="I48.0")
        self.htn = DiagnosisCode.objects.get(code="I10")

    def test_tab_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("diagnosis_list", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 302)

    def test_add_from_a_visit_edit_and_delete(self):
        visit = make_visit(self.patient)
        url = reverse("diagnosis_new", args=[self.patient.pk])
        response = self.client.get(url, {"visit": visit.pk})
        self.assertEqual(response.context["form"].initial["visit"], visit.pk)
        self.assertContains(response, f'data-pk="{self.af.pk}"')

        response = self.client.post(f"{url}?visit={visit.pk}", {
            "code": self.af.pk, "status": "active", "onset_date": "2026-04-01",
            "visit": visit.pk, "notes": "On anticoagulation",
        })
        self.assertRedirects(response, reverse("diagnosis_list", args=[self.patient.pk]))
        diagnosis = Diagnosis.objects.get()
        self.assertEqual(
            (diagnosis.patient, diagnosis.visit, diagnosis.created_by), (self.patient, visit, self.user)
        )

        self.client.post(reverse("diagnosis_edit", args=[diagnosis.pk]), {
            "code": self.af.pk, "status": "resolved", "onset_date": "", "visit": "", "notes": "",
        })
        diagnosis.refresh_from_db()
        self.assertEqual(diagnosis.status, Diagnosis.Status.RESOLVED)

        self.client.post(reverse("diagnosis_delete", args=[diagnosis.pk]))
        self.assertFalse(Diagnosis.objects.exists())

    def test_another_patients_visit_is_not_offered(self):
        other_visit = make_visit(Patient.objects.create(first_name="Other", last_name="One"))
        url = reverse("diagnosis_new", args=[self.patient.pk])
        response = self.client.get(url, {"visit": other_visit.pk})
        self.assertNotIn("visit", response.context["form"].initial)
        response = self.client.post(url, {"code": self.af.pk, "status": "active", "visit": other_visit.pk})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Diagnosis.objects.exists())

    def test_typed_code_without_a_choice_asks_to_pick_one(self):
        response = self.client.post(
            reverse("diagnosis_new", args=[self.patient.pk]), {"code": "", "status": "active"}
        )
        self.assertContains(response, "Choose a code from the suggestions.")

    def test_retired_codes_are_not_offered_but_stay_on_old_diagnoses(self):
        diagnosis = Diagnosis.objects.create(patient=self.patient, code=self.htn)
        DiagnosisCode.objects.filter(pk=self.htn.pk).update(is_active=False)
        new = self.client.get(reverse("diagnosis_new", args=[self.patient.pk]))
        self.assertNotContains(new, f'data-pk="{self.htn.pk}"')
        edit = self.client.get(reverse("diagnosis_edit", args=[diagnosis.pk]))
        self.assertContains(edit, f'data-pk="{self.htn.pk}"')

    def test_active_problems_on_the_overview(self):
        Diagnosis.objects.create(patient=self.patient, code=self.af)
        Diagnosis.objects.create(patient=self.patient, code=self.htn, status=Diagnosis.Status.RESOLVED)
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertEqual([d.code for d in response.context["active_diagnoses"]], [self.af])
        self.assertContains(response, "Paroxysmal atrial fibrillation")

    def test_problem_list_shows_active_first(self):
        Diagnosis.objects.create(patient=self.patient, code=self.af, status=Diagnosis.Status.RESOLVED)
        Diagnosis.objects.create(patient=self.patient, code=self.htn)
        response = self.client.get(reverse("diagnosis_list", args=[self.patient.pk]))
        self.assertEqual(
            [d.code for d in response.context["diagnoses"]], [self.htn, self.af]
        )

    def test_visit_menu_links_to_add_diagnosis(self):
        visit = make_visit(self.patient)
        response = self.client.get(reverse("patient_visits", args=[self.patient.pk]))
        self.assertContains(
            response, f'{reverse("diagnosis_new", args=[self.patient.pk])}?visit={visit.pk}'
        )
