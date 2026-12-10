from datetime import date, timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from ..forms import PatientForm
from ..models import (
    Patient,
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

    def test_delete_button_present_on_edit_form(self):
        patient = Patient.objects.create(
            first_name="Ivy", last_name="Lee", date_of_birth=None
        )
        self._login()
        response = self.client.get(f"/patient/edit/{patient.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/patient/delete/{patient.pk}/")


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
