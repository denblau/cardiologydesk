from datetime import date, timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from ..forms import AdmissionForm, BillForm, PatientForm, VisitForm
from ..models import (
    Admission,
    AuditLog,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Doctor,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)
from ..validators import validate_cnp


def make_cnp(prefix):
    remainder = sum(int(a) * int(b) for a, b in zip(prefix, "279146358279", strict=True)) % 11
    return prefix + str(1 if remainder == 10 else remainder)


class CNPValidationTest(TestCase):
    def test_valid_centuries_and_checksum_remainder_ten(self):
        for prefix in ("190010101001", "290010101001", "304022901001", "404022901001",
                       "500022901001", "600022901001", "700022901001", "800022901001",
                       "900022901001", "190010101002"):
            with self.subTest(prefix=prefix):
                validate_cnp(make_cnp(prefix))

    def test_invalid_values(self):
        for cnp in ("", "123", "a" * 13, "١" * 13, "0" * 13,
                    make_cnp("190023001001"), make_cnp("190010100001"),
                    make_cnp("190010101000"), make_cnp("190010101001")[:-1] + "9"):
            with self.subTest(cnp=cnp), self.assertRaises(ValidationError):
                validate_cnp(cnp)

    def test_model_validation_rejects_invalid_cnp(self):
        patient = Patient(first_name="Ana", last_name="Pop", date_of_birth=date(1990, 1, 1),
                          medical_history="None", cnp="123")
        with self.assertRaises(ValidationError) as error:
            patient.full_clean()
        self.assertIn("cnp", error.exception.message_dict)


class PatientComputedAgeTest(TestCase):
    def test_full_name_and_str(self):
        patient = Patient(pk=5, first_name="Ana", last_name="Pop")
        self.assertEqual(patient.full_name, "Ana Pop")
        self.assertEqual(str(patient), "Patient 5 - Ana Pop")

    @patch("registryform.models.patients.timezone.localdate")
    def test_age_uses_local_date(self, localdate):
        localdate.return_value = date(2026, 1, 1)
        patient = Patient(first_name="Ana", last_name="Pop", date_of_birth=date(2000, 1, 2))
        self.assertEqual(patient.computed_age, 25)

    def test_no_dob_returns_none(self):
        patient = Patient(first_name="Jane", last_name="Doe", date_of_birth=None)
        self.assertIsNone(patient.computed_age)

    def test_age_is_correct(self):
        # Someone born exactly 30 years ago today should be 30.
        today = timezone.localdate()
        dob = today.replace(year=today.year - 30)
        patient = Patient(first_name="John", last_name="Smith", date_of_birth=dob)
        self.assertEqual(patient.computed_age, 30)

    def test_birthday_not_yet_this_year(self):
        # Birthday is tomorrow → still one year younger.
        tomorrow = timezone.localdate() + timedelta(days=1)
        dob = tomorrow.replace(year=tomorrow.year - 25)
        patient = Patient(first_name="Alice", last_name="Brown", date_of_birth=dob)
        self.assertEqual(patient.computed_age, 24)

    def test_birthday_was_yesterday(self):
        # Birthday was yesterday → already had the birthday this year.
        yesterday = timezone.localdate() - timedelta(days=1)
        dob = yesterday.replace(year=yesterday.year - 25)
        patient = Patient(first_name="Bob", last_name="Green", date_of_birth=dob)
        self.assertEqual(patient.computed_age, 25)


class PatientListViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="nurse", password="pass1234")

    def _login(self):
        self.client.login(username="nurse", password="pass1234")

    def test_age_displayed_for_patient_with_dob(self):
        dob = date.today().replace(year=date.today().year - 40)
        Patient.objects.create(first_name="Carol", last_name="White", date_of_birth=dob)
        self._login()
        response = self.client.get("/patients/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "40")

    def test_dash_displayed_for_patient_without_dob(self):
        Patient.objects.create(first_name="Dave", last_name="Black", date_of_birth=None)
        self._login()
        response = self.client.get("/patients/")
        self.assertEqual(response.status_code, 200)
        # Template renders &ndash; when age is None.
        self.assertContains(response, "&ndash;")

    def test_list_requires_login(self):
        response = self.client.get("/patients/")
        # Unauthenticated users are redirected to login.
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_search_by_first_name_returns_match(self):
        Patient.objects.create(first_name="Alice", last_name="Smith", date_of_birth=None)
        Patient.objects.create(first_name="Bob", last_name="Jones", date_of_birth=None)
        self._login()
        response = self.client.get("/patients/", {"q": "alice"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alice")
        self.assertNotContains(response, "Bob")

    def test_search_by_last_name_returns_match(self):
        Patient.objects.create(first_name="Carol", last_name="Taylor", date_of_birth=None)
        Patient.objects.create(first_name="Dan", last_name="Walker", date_of_birth=None)
        self._login()
        response = self.client.get("/patients/", {"q": "Taylor"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Carol")
        self.assertNotContains(response, "Dan")

    def test_search_no_results_shows_empty_message(self):
        Patient.objects.create(first_name="Grace", last_name="Hill", date_of_birth=None)
        self._login()
        response = self.client.get("/patients/", {"q": "zzznomatch"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No patients found.")

    def test_delete_button_absent_in_list(self):
        Patient.objects.create(first_name="Hank", last_name="Moore", date_of_birth=None)
        self._login()
        response = self.client.get("/patients/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "/patient/delete/")

    def test_archive_button_present_on_edit_form(self):
        patient = Patient.objects.create(
            first_name="Ivy", last_name="Lee", date_of_birth=None
        )
        self._login()
        response = self.client.get(f"/patient/edit/{patient.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/patient/archive/{patient.pk}/")


class PatientFormTest(TestCase):
    def test_patient_form_uses_expected_fields(self):
        form = PatientForm()
        self.assertEqual(
            list(form.fields.keys()),
            ["first_name", "last_name", "date_of_birth", "cnp", "sex", "phone", "email",
             "address", "emergency_contact_name", "emergency_contact_phone", "cnas_insured",
             "insurance_house", "private_insurer", "medical_history"],
        )

    def test_patient_form_template_renders_expected_inputs(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        User.objects.create_user(username="doctor2", password="pass1234")

        self.client.login(username="doctor2", password="pass1234")
        response = self.client.get("/patient/new/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="id_first_name"')
        self.assertContains(response, 'id="id_last_name"')
        self.assertContains(response, 'id="id_medical_history"')
        self.assertContains(response, 'id="id_date_of_birth"')
        for field in ("cnp", "sex", "phone", "email", "address", "emergency_contact_name",
                      "emergency_contact_phone", "cnas_insured", "insurance_house", "private_insurer"):
            self.assertContains(response, f'id="id_{field}"')

    def test_cnp_prefills_only_missing_demographics(self):
        data = {"first_name": "Ana", "last_name": "Pop", "medical_history": "None", "cnp": make_cnp("290010101001")}
        form = PatientForm(data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["date_of_birth"], date(1990, 1, 1))
        self.assertEqual(form.cleaned_data["sex"], Patient.Sex.FEMALE)
        data.update(date_of_birth="1985-02-03", sex=Patient.Sex.MALE)
        form = PatientForm(data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["date_of_birth"], date(1985, 2, 3))
        self.assertEqual(form.cleaned_data["sex"], Patient.Sex.MALE)

    def test_ambiguous_century_and_sex_are_not_guessed(self):
        for prefix, sex in (("700022901001", Patient.Sex.MALE), ("800022901001", Patient.Sex.FEMALE),
                            ("900022901001", "")):
            form = PatientForm({"first_name": "Ana", "last_name": "Pop", "medical_history": "None",
                                "cnp": make_cnp(prefix)})
            self.assertTrue(form.is_valid(), form.errors)
            self.assertIsNone(form.cleaned_data["date_of_birth"])
            self.assertEqual(form.cleaned_data["sex"], sex)

    def test_invalid_cnp_and_email_are_rejected(self):
        form = PatientForm({"first_name": "Ana", "last_name": "Pop", "medical_history": "None",
                            "cnp": "123", "email": "not-an-email"})
        self.assertFalse(form.is_valid())
        self.assertIn("cnp", form.errors)
        self.assertIn("email", form.errors)

    def test_demographics_saved_encrypted_and_rendered_on_edit(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_user(username="demographics")
        self.client.force_login(user)
        values = {
            "first_name": "Ana", "last_name": "Pop", "medical_history": "None",
            "cnp": make_cnp("290010101001"), "phone": "0700000000", "email": "ana@example.com",
            "address": "Example address", "emergency_contact_name": "Emergency person",
            "emergency_contact_phone": "0711111111", "cnas_insured": "True",
            "insurance_house": "Example house", "private_insurer": "Example insurer",
        }
        response = self.client.post("/patient/new/", values)
        self.assertEqual(response.status_code, 302)
        patient = Patient.objects.get(first_name="Ana")
        self.assertTrue(patient.cnas_insured)
        self.assertEqual(patient.date_of_birth, date(1990, 1, 1))
        encrypted = ("cnp", "phone", "email", "address", "emergency_contact_name",
                     "emergency_contact_phone", "insurance_house", "private_insurer")
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT {', '.join(encrypted)} FROM registryform_patient WHERE id = %s", [patient.pk])
            stored = cursor.fetchone()
        for field, ciphertext in zip(encrypted, stored, strict=True):
            self.assertEqual(getattr(patient, field), values[field])
            self.assertNotIn(values[field], str(ciphertext))
        historical = patient.history.first()
        self.assertEqual(historical.cnp, values["cnp"])
        with connection.cursor() as cursor:
            cursor.execute("SELECT cnp FROM registryform_historicalpatient WHERE history_id = %s",
                           [historical.history_id])
            self.assertNotIn(values["cnp"], str(cursor.fetchone()[0]))
        response = self.client.get(f"/patient/edit/{patient.pk}/")
        for field in encrypted:
            self.assertContains(response, values[field])


class PatientFormOptionalHistoryTest(TestCase):
    def test_medical_history_is_optional(self):
        form = PatientForm(data={"first_name": "Ana", "last_name": "Pop", "cnas_insured": "unknown"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(form.fields["medical_history"].required)


class PatientArchiveTest(TestCase):
    """Patients are archived, never deleted from the app (#52)."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(username="archiver", password="pass1234")
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(first_name="Ada", last_name="Old")
        self.other = Patient.objects.create(first_name="Ben", last_name="Active")
        self.doctor = Doctor.objects.create(first_name="Doc", last_name="Heart")
        self.room = Room.objects.create(name="Exam 52", room_type="examination")
        self.ward = Room.objects.create(name="Ward 52", room_type="ward")
        self.bed = Bed.objects.create(label="W-52", room=self.ward)

    def _visit(self, start, patient=None, **kwargs):
        return Visit.objects.create(
            patient=patient or self.patient, start_time=start, doctor=self.doctor,
            room=self.room, **kwargs,
        )

    def _admission(self, start, patient=None):
        return Admission.objects.create(
            patient=patient or self.patient, doctor=self.doctor, bed=self.bed,
            admission_date=start,
        )

    # Archiving
    def test_archive_keeps_records_and_records_who(self):
        visit = self._visit(timezone.now() - timedelta(days=30))
        response = self.client.post(f"/patient/archive/{self.patient.pk}/", follow=True)
        self.assertRedirects(response, "/patients/")
        self.patient.refresh_from_db()
        self.assertTrue(self.patient.is_archived)
        self.assertEqual(self.patient.archived_by, self.user)
        self.assertIsNotNone(self.patient.archived_at)
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())
        self.assertEqual(self.patient.history.first().history_user, self.user)

    def test_archive_refused_while_bookings_are_upcoming(self):
        visit = self._visit(timezone.now() + timedelta(days=2))
        admission = self._admission(timezone.now() + timedelta(days=5))
        url = f"/patient/archive/{self.patient.pk}/"
        response = self.client.get(url)
        self.assertContains(response, "can't be archived yet")
        self.assertContains(response, f"/visit/edit/{visit.pk}/")
        self.assertContains(response, f"/admission/edit/{admission.pk}/")
        response = self.client.post(url, follow=True)
        self.assertRedirects(response, url)
        self.assertContains(response, "Cancel or move")
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.is_archived)

    def test_cancelled_visits_and_current_admission_rules(self):
        self._visit(timezone.now() + timedelta(days=2), status=Visit.STATUS_CANCELLED)
        visits, admissions = self.patient.upcoming_bookings()
        self.assertFalse(visits.exists())
        # Admitted now, discharged later: still blocks archiving.
        self._admission(timezone.now() - timedelta(hours=1))
        with self.assertRaises(ValidationError):
            self.patient.archive(self.user)

    def test_archive_page_offers_confirmation_without_bookings(self):
        response = self.client.get(f"/patient/archive/{self.patient.pk}/")
        self.assertContains(response, "Archive Ada Old?")
        self.assertContains(response, "Nothing is deleted")

    def test_delete_url_is_gone(self):
        response = self.client.post(f"/patient/delete/{self.patient.pk}/")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Patient.objects.filter(pk=self.patient.pk).exists())

    # Restoring
    def test_restore_is_post_only_and_clears_archive_state(self):
        self.patient.archive(self.user)
        url = f"/patient/restore/{self.patient.pk}/"
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, follow=True)
        self.assertRedirects(response, f"/patient/{self.patient.pk}/")
        self.assertContains(response, "Ada Old was restored.")
        self.patient.refresh_from_db()
        self.assertFalse(self.patient.is_archived)
        self.assertIsNone(self.patient.archived_at)
        self.assertIsNone(self.patient.archived_by)

    def test_patient_page_shows_banner_for_archived_patient(self):
        response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertContains(response, f"/patient/archive/{self.patient.pk}/")
        self.patient.archive(self.user)
        response = self.client.get(f"/patient/{self.patient.pk}/")
        self.assertContains(response, "This patient was archived on")
        self.assertContains(response, f"/patient/restore/{self.patient.pk}/")
        self.assertNotContains(response, f"/visit/new/?patient={self.patient.pk}")
        response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertNotContains(response, f"/patient/archive/{self.patient.pk}/")

    # Lists
    def test_list_hides_archived_unless_asked(self):
        self.patient.archive(self.user)
        response = self.client.get("/patients/")
        self.assertEqual(list(response.context["patients"]), [self.other])
        response = self.client.get("/patients/?archived=1")
        self.assertEqual(set(response.context["patients"]), {self.patient, self.other})
        self.assertContains(response, "Archived</span>")
        self.assertContains(response, 'id="show-archived" checked')
        # No booking links in an archived patient's row menu.
        self.assertNotContains(response, f"/visit/new/?patient={self.patient.pk}")
        self.assertContains(response, f"/visit/new/?patient={self.other.pk}")

    # Booking rules
    def test_archived_patient_cannot_get_new_visit_or_admission(self):
        self.patient.archive(self.user)
        start = timezone.now() + timedelta(days=1)
        visit = Visit(patient=self.patient, start_time=start, doctor=self.doctor, room=self.room)
        with self.assertRaises(ValidationError) as error:
            visit.full_clean()
        self.assertIn("patient", error.exception.message_dict)
        admission = Admission(
            patient=self.patient, doctor=self.doctor, bed=self.bed, admission_date=start
        )
        with self.assertRaises(ValidationError) as error:
            admission.full_clean()
        self.assertIn("patient", error.exception.message_dict)

    def test_moving_a_booking_to_an_archived_patient_is_refused(self):
        visit = self._visit(timezone.now() - timedelta(days=3), patient=self.other)
        self.patient.archive(self.user)
        visit.patient = self.patient
        with self.assertRaises(ValidationError):
            visit.full_clean()

    def test_archived_patients_past_bookings_can_still_be_edited(self):
        visit = self._visit(timezone.now() - timedelta(days=3))
        admission = self._admission(timezone.now() - timedelta(days=10))
        self.patient.archive(self.user)
        visit.details = "Corrected note"
        visit.full_clean()
        admission.reason = "Corrected reason"
        admission.full_clean()
        form = VisitForm(instance=visit)
        self.assertIn(self.patient, form.fields["patient"].queryset)
        self.assertIn(self.patient, AdmissionForm(instance=admission).fields["patient"].queryset)

    def test_new_booking_forms_and_datalist_offer_active_patients_only(self):
        self.patient.archive(self.user)
        self.assertNotIn(self.patient, VisitForm().fields["patient"].queryset)
        self.assertNotIn(self.patient, AdmissionForm().fields["patient"].queryset)
        for url in ("/visit/new/", "/admission/new/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(list(response.context["patients"]), [self.other])
                response = self.client.post(url, {"patient": self.patient.pk})
                self.assertIn("patient", response.context["form"].errors)
        # Bills and measurements still accept archived patients (past care).
        self.assertIn(self.patient, BillForm().fields["patient"].queryset)


class PatientPageTest(TestCase):
    """The patient page and its tabs (#55)."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        self.user = get_user_model().objects.create_user(username="viewer", password="pass1234")
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(
            first_name="Ana", last_name="Radu", sex=Patient.Sex.FEMALE,
            date_of_birth=date(1970, 1, 1),
        )
        self.other = Patient.objects.create(first_name="Otto", last_name="Else")
        self.doctor = Doctor.objects.create(first_name="Doc", last_name="Heart")
        self.room = Room.objects.create(name="Exam 55", room_type="examination")
        self.bed = Bed.objects.create(
            label="W-55", room=Room.objects.create(name="Ward 55", room_type="ward")
        )
        self.code = ConsultationCode.objects.create(
            code="CONS-55", description="Consultation", fixed_cost="100.00"
        )
        now = timezone.now()
        self.past = self._visit(now - timedelta(days=10), details="Chest pain follow-up")
        self.next = self._visit(now + timedelta(days=3))
        self._visit(now + timedelta(days=1), status=Visit.STATUS_CANCELLED)
        self.admission = Admission.objects.create(
            patient=self.patient, doctor=self.doctor, bed=self.bed,
            admission_date=now - timedelta(hours=2),
        )

    def _visit(self, start, patient=None, **kwargs):
        return Visit.objects.create(
            patient=patient or self.patient, start_time=start, doctor=self.doctor,
            room=self.room, **kwargs,
        )

    def _tab_urls(self, pk):
        return [
            f"/patient/{pk}/",
            f"/patient/{pk}/visits/",
            f"/patient/{pk}/admissions/",
            f"/patient/{pk}/measurements/",
            f"/patient/{pk}/medication-plan/",
            f"/patient/{pk}/bills/",
        ]

    def test_overview_summarises_the_record(self):
        ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-01-01", systolic_bp=150, diastolic_bp=90
        )
        ClinicalMeasurement.objects.create(
            patient=self.patient, measured_at="2026-02-01", systolic_bp=128, diastolic_bp=82,
            heart_rate=64,
        )
        plan = MedicationPlan.objects.create(patient=self.patient)
        MedicationEntry.objects.create(
            plan=plan, name="Bisoprolol", quantity="5 mg", frequency="once daily"
        )
        Bill.objects.create(patient=self.patient, visit=self.past, consultation_code=self.code)

        response = self.client.get(f"/patient/{self.patient.pk}/")

        self.assertEqual(response.context["next_visit"], self.next)  # cancelled one skipped
        self.assertEqual(response.context["last_visit"], self.past)
        self.assertEqual(response.context["current_admission"], self.admission)
        self.assertContains(response, "Admitted now")
        self.assertContains(response, "Chest pain follow-up")
        self.assertContains(response, "128/82 mmHg")
        self.assertNotContains(response, "150/90")
        self.assertContains(response, "Bisoprolol")
        self.assertContains(response, "CONS-55")
        self.assertContains(response, "Unpaid balance:")

    def test_overview_of_an_empty_record(self):
        response = self.client.get(f"/patient/{self.other.pk}/")
        self.assertContains(response, "None scheduled")
        self.assertContains(response, "No visits yet")
        self.assertContains(response, "No unpaid bills.")
        self.assertFalse(MedicationPlan.objects.filter(patient=self.other).exists())

    def test_header_and_tabs_on_every_tab(self):
        for url in self._tab_urls(self.patient.pk):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Ana Radu")
                self.assertContains(response, "Female")
                self.assertContains(response, f'href="{url}" aria-current="page"')
                for tab_url in self._tab_urls(self.patient.pk):
                    self.assertContains(response, f'href="{tab_url}"')
                self.assertContains(response, f"/patient/edit/{self.patient.pk}/")
                self.assertContains(response, f"/visit/new/?patient={self.patient.pk}")
                self.assertContains(response, f"/measurement/new/?patient={self.patient.pk}")

    def test_unknown_patient_is_404(self):
        for url in self._tab_urls(999999):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_tabs_list_only_this_patients_records(self):
        other_visit = self._visit(timezone.now() + timedelta(days=20), patient=self.other)
        other_bill = Bill.objects.create(
            patient=self.other, visit=other_visit, consultation_code=self.code,
            additional_cost="7.00",
        )
        Bill.objects.create(patient=self.patient, visit=self.past, consultation_code=self.code)

        visits = self.client.get(f"/patient/{self.patient.pk}/visits/").context["visits"]
        self.assertEqual(len(visits), 3)
        self.assertNotIn(other_visit, visits)
        self.assertEqual(visits[0], self.next)  # newest first
        admissions = self.client.get(f"/patient/{self.patient.pk}/admissions/").context["admissions"]
        self.assertEqual(list(admissions), [self.admission])
        bills = self.client.get(f"/patient/{self.patient.pk}/bills/").context["bills"]
        self.assertNotIn(other_bill, bills)
        self.assertEqual(len(bills), 1)

    def test_patient_related_pages_link_to_the_patient_page(self):
        Bill.objects.create(patient=self.patient, visit=self.past, consultation_code=self.code)
        link = f'href="/patient/{self.patient.pk}/"'
        for url in ("/patients/", "/visits/", "/admissions/", "/bills/",
                    f"/patient/{self.patient.pk}/visits/",
                    f"/patient/archive/{self.patient.pk}/"):
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), link)

    def test_patient_page_access_is_audited(self):
        for url in self._tab_urls(self.patient.pk):
            with self.subTest(url=url):
                AuditLog.objects.all().delete()
                self.client.get(url)
                self.assertTrue(AuditLog.objects.filter(path=url, user=self.user).exists())

    def test_edit_page_keeps_only_the_form(self):
        response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertNotContains(response, "View / edit plan")
        self.assertContains(response, f'href="/patient/{self.patient.pk}/"')  # Cancel


class PatientListOrderSearchTest(TestCase):
    """Patients list by last name, searchable by ID (review item 11), and
    page links on the patient tabs."""

    def setUp(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_user(username="finder", password="pass1234")
        self.client.force_login(user)
        self.zed = Patient.objects.create(first_name="Ana", last_name="Zed")
        self.able = Patient.objects.create(first_name="Ion", last_name="Able")

    def test_ordered_by_last_name(self):
        response = self.client.get("/patients/")
        self.assertEqual(list(response.context["patients"]), [self.able, self.zed])

    def test_search_by_patient_id(self):
        response = self.client.get("/patients/", {"q": str(self.zed.pk)})
        self.assertIn(self.zed, response.context["patients"])
        self.assertNotIn(self.able, response.context["patients"])

    def test_patient_tab_pagination_shows_page_links(self):
        room = Room.objects.create(name="Cabinet P", room_type="examination")
        start = timezone.now() - timedelta(days=60)
        for i in range(26):
            Visit.objects.create(
                patient=self.zed, room=room, start_time=start + timedelta(days=i), duration=30
            )
        response = self.client.get(f"/patient/{self.zed.pk}/visits/")
        self.assertContains(response, "?page=2")
