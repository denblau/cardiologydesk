from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from simple_history.admin import SimpleHistoryAdmin

from ..models import Allergy, MedicationEntry, MedicationPlan, Patient


class AllergyModelTest(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(first_name="Ana", last_name="Alergic")

    def allergy(self, substance, severity=Allergy.Severity.MODERATE, patient=None):
        return Allergy.objects.create(
            patient=patient or self.patient, substance=substance, severity=severity
        )

    def test_matches_either_way_ignoring_case(self):
        penicillin = self.allergy("Penicillin")
        self.assertTrue(penicillin.matches("penicillin V 500 mg"))
        self.assertTrue(penicillin.matches("PENICILLIN"))
        self.assertTrue(self.allergy("Aspirin 75 mg").matches("aspirin"))
        self.assertFalse(penicillin.matches("Amoxicillin"))

    def test_very_short_names_never_match(self):
        self.assertFalse(self.allergy("Fe").matches("Ferrous sulfate"))
        self.assertFalse(self.allergy("Latex").matches("la"))

    def test_most_severe_first(self):
        mild = self.allergy("Latex", Allergy.Severity.MILD)
        severe = self.allergy("Penicillin", Allergy.Severity.SEVERE)
        moderate = self.allergy("Iodine", Allergy.Severity.MODERATE)
        self.assertEqual(Allergy.for_patient(self.patient), [severe, moderate, mild])

    def test_summaries_by_patient(self):
        other = Patient.objects.create(first_name="No", last_name="Allergies")
        self.allergy("Latex", Allergy.Severity.MILD)
        self.allergy("Penicillin", Allergy.Severity.SEVERE)
        summaries = Allergy.summaries_by_patient([self.patient.pk, other.pk])
        self.assertEqual(summaries, {self.patient.pk: "Penicillin (Severe), Latex (Mild)"})

    def test_substance_is_encrypted_and_history_is_kept(self):
        allergy = self.allergy("Penicillin")
        field = Allergy._meta.get_field("substance")
        self.assertEqual(type(field).__name__, "EncryptedTextField")
        self.assertEqual(allergy.history.count(), 1)

    def test_admin_keeps_history(self):
        self.assertIsInstance(admin.site._registry[Allergy], SimpleHistoryAdmin)


class AllergyViewsTest(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="nurse", password="pass1234")
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Alergic")

    def test_tab_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("allergy_list", args=[self.patient.pk]))
        self.assertEqual(response.status_code, 302)

    def test_add_edit_and_delete(self):
        response = self.client.post(
            reverse("allergy_new", args=[self.patient.pk]),
            {"substance": "Penicillin", "severity": "severe", "reaction": "Rash", "recorded_on": "2026-12-01"},
        )
        self.assertRedirects(response, reverse("allergy_list", args=[self.patient.pk]))
        allergy = Allergy.objects.get()
        self.assertEqual((allergy.patient, allergy.created_by), (self.patient, self.user))

        self.client.post(
            reverse("allergy_edit", args=[allergy.pk]),
            {"substance": "Penicillin", "severity": "mild", "reaction": "", "recorded_on": "2026-12-01"},
        )
        allergy.refresh_from_db()
        self.assertEqual(allergy.severity, Allergy.Severity.MILD)

        response = self.client.post(reverse("allergy_delete", args=[allergy.pk]))
        self.assertRedirects(response, reverse("allergy_list", args=[self.patient.pk]))
        self.assertFalse(Allergy.objects.exists())

    def test_tab_order(self):
        """New tabs go at the end: Allergies after Bills, then Diagnoses (#61)."""
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        urls = [tab["url"] for tab in response.context["patient_tabs"]]
        expected = [
            "patient_detail", "patient_visits", "patient_admissions", "measurement_list",
            "medication_plan", "patient_bills", "allergy_list", "diagnosis_list",
        ]
        self.assertEqual(urls, [reverse(name, args=[self.patient.pk]) for name in expected])

    def test_unknown_patient_is_404(self):
        self.assertEqual(self.client.get(reverse("allergy_new", args=[999999])).status_code, 404)

    def test_banner_on_every_patient_tab(self):
        Allergy.objects.create(patient=self.patient, substance="Penicillin", reaction="Anaphylaxis",
                               severity=Allergy.Severity.SEVERE)
        for url_name in ("patient_detail", "patient_visits", "medication_plan", "allergy_list"):
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name, args=[self.patient.pk]))
                self.assertContains(response, "Allergies:")
                self.assertContains(response, "Penicillin</span> (Severe) – Anaphylaxis")

    def test_no_banner_without_allergies(self):
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertNotContains(response, "alert-danger")

    def test_picker_carries_each_patients_allergies(self):
        Allergy.objects.create(patient=self.patient, substance="Latex", severity=Allergy.Severity.MILD)
        other = Patient.objects.create(first_name="Clear", last_name="Patient")
        response = self.client.get(reverse("visit_new"))
        html = response.content.decode()
        self.assertRegex(html, rf'data-pk="{self.patient.pk}"\s*data-allergies="Latex \(Mild\)"')
        self.assertRegex(html, rf'data-pk="{other.pk}"\s*>')
        self.assertContains(response, 'id="patient-allergy-alert" hidden')


class MedicationAllergyCheckTest(TestCase):
    """Adding a medication that matches an allergy needs a confirmation (#60)."""

    def setUp(self):
        user = get_user_model().objects.create_user(username="doc", password="pass1234")
        self.client.force_login(user)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Alergic")
        self.plan = MedicationPlan.objects.create(patient=self.patient)
        Allergy.objects.create(patient=self.patient, substance="Penicillin", severity=Allergy.Severity.SEVERE)

    def post(self, url, name, **extra):
        data = {"plan": self.plan.pk, "name": name, "quantity": "500 mg", "frequency": "3x daily"}
        data.update(extra)
        return self.client.post(url, data)

    def test_matching_medication_needs_confirmation(self):
        response = self.post(reverse("medication_entry_new"), "Penicillin V")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "matches the patient&#x27;s allergy to Penicillin (Severe)")
        self.assertContains(response, 'name="confirm_allergy"')
        self.assertFalse(MedicationEntry.objects.exists())

        response = self.post(reverse("medication_entry_new"), "Penicillin V", confirm_allergy="on")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(MedicationEntry.objects.get().name, "Penicillin V")

    def test_other_medication_saves_without_asking(self):
        response = self.post(reverse("medication_entry_new"), "Bisoprolol")
        self.assertEqual(response.status_code, 302)

    def test_editing_the_dose_does_not_ask_again(self):
        entry = MedicationEntry.objects.create(
            plan=self.plan, name="Penicillin V", quantity="250 mg", frequency="daily"
        )
        response = self.post(reverse("medication_entry_edit", args=[entry.pk]), "Penicillin V")
        self.assertEqual(response.status_code, 302)

    def test_edit_shows_patient_allergy(self):
        entry = MedicationEntry.objects.create(plan=self.plan, name="Bisoprolol", quantity="5 mg", frequency="daily")
        response = self.client.get(reverse("medication_entry_edit", args=[entry.pk]))
        self.assertEqual(response.context["plan"], self.plan)
        self.assertContains(response, "Penicillin")

    def test_plan_flags_matching_medication(self):
        MedicationEntry.objects.create(plan=self.plan, name="Penicillin V", quantity="1", frequency="1")
        MedicationEntry.objects.create(plan=self.plan, name="Bisoprolol", quantity="1", frequency="1")
        response = self.client.get(reverse("medication_plan", args=[self.patient.pk]))
        self.assertContains(response, "Allergy: Penicillin", count=1)

    def test_overview_flags_matching_medication(self):
        MedicationEntry.objects.create(plan=self.plan, name="Penicillin V", quantity="1", frequency="1")
        response = self.client.get(reverse("patient_detail", args=[self.patient.pk]))
        self.assertContains(response, "Allergy: Penicillin", count=1)

    def test_medication_form_shows_the_banner(self):
        response = self.client.get(reverse("medication_entry_new"), {"plan": self.plan.pk})
        self.assertContains(response, "Allergies:")
