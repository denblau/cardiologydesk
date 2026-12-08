import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.models import ProtectedError
from django.template.loader import render_to_string
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from encrypted_model_fields.fields import decrypt_str

from .form_mixins import FormControlMixin
from .forms import AdmissionForm, ClinicalMeasurementForm, PatientForm, VisitForm
from .models import (
    Admission,
    AuditLog,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Doctor,
    Encounter,
    InvoiceCounter,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)


class PatientComputedAgeTest(TestCase):
    def test_no_dob_returns_none(self):
        patient = Patient(firstname="Jane", lastname="Doe", dateofbirth=None)
        self.assertIsNone(patient.computed_age)

    def test_age_is_correct(self):
        # Someone born exactly 30 years ago today should be 30.
        dob = date.today().replace(year=date.today().year - 30)
        patient = Patient(firstname="John", lastname="Smith", dateofbirth=dob)
        self.assertEqual(patient.computed_age, 30)

    def test_birthday_not_yet_this_year(self):
        # Birthday is tomorrow → still one year younger.
        tomorrow = date.today() + timedelta(days=1)
        dob = tomorrow.replace(year=tomorrow.year - 25)
        patient = Patient(firstname="Alice", lastname="Brown", dateofbirth=dob)
        self.assertEqual(patient.computed_age, 24)

    def test_birthday_was_yesterday(self):
        # Birthday was yesterday → already had the birthday this year.
        yesterday = date.today() - timedelta(days=1)
        dob = yesterday.replace(year=yesterday.year - 25)
        patient = Patient(firstname="Bob", lastname="Green", dateofbirth=dob)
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
        Patient.objects.create(firstname="Carol", lastname="White", dateofbirth=dob)
        self._login()
        response = self.client.get("/patients/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "40")

    def test_dash_displayed_for_patient_without_dob(self):
        Patient.objects.create(firstname="Dave", lastname="Black", dateofbirth=None)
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

    def test_search_by_firstname_returns_match(self):
        Patient.objects.create(firstname="Alice", lastname="Smith", dateofbirth=None)
        Patient.objects.create(firstname="Bob", lastname="Jones", dateofbirth=None)
        self._login()
        response = self.client.get("/patients/", {"q": "alice"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alice")
        self.assertNotContains(response, "Bob")

    def test_search_by_lastname_returns_match(self):
        Patient.objects.create(firstname="Carol", lastname="Taylor", dateofbirth=None)
        Patient.objects.create(firstname="Dan", lastname="Walker", dateofbirth=None)
        self._login()
        response = self.client.get("/patients/", {"q": "Taylor"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Carol")
        self.assertNotContains(response, "Dan")

    def test_search_no_results_shows_empty_message(self):
        Patient.objects.create(firstname="Grace", lastname="Hill", dateofbirth=None)
        self._login()
        response = self.client.get("/patients/", {"q": "zzznomatch"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No patients found.")

    def test_delete_button_absent_in_list(self):
        Patient.objects.create(firstname="Hank", lastname="Moore", dateofbirth=None)
        self._login()
        response = self.client.get("/patients/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "/patient/delete/")

    def test_delete_button_present_on_edit_form(self):
        patient = Patient.objects.create(
            firstname="Ivy", lastname="Lee", dateofbirth=None
        )
        self._login()
        response = self.client.get(f"/patient/edit/{patient.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/patient/delete/{patient.pk}/")


class VisitFormTest(TestCase):
    def test_patient_choice_label_includes_pk_and_full_name(self):
        patient = Patient.objects.create(
            firstname="Jane", lastname="Doe", dateofbirth=None
        )

        form = VisitForm()
        label = form.fields["patientnumber"].label_from_instance(patient)
        self.assertEqual(label, f"{patient.pk} - Jane Doe")

    def test_visit_form_template_renders_patient_datalist(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        User.objects.create_user(username="doctor", password="pass1234")
        Patient.objects.create(firstname="Jane", lastname="Doe", dateofbirth=None)

        self.client.login(username="doctor", password="pass1234")
        response = self.client.get("/visit/new/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="id_patientnumber"')
        self.assertContains(response, "patient-list")
        self.assertContains(response, "Jane Doe")

    def test_visit_form_renders_room_dropdown(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        User.objects.create_user(username="nurse2", password="pass1234")
        Room.objects.create(name="101", location="Floor 2")

        self.client.login(username="nurse2", password="pass1234")
        response = self.client.get("/visit/new/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="id_room"')
        self.assertContains(response, "101")


class VisitListSearchTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="searcher", password="pass1234")
        self.doctor = Doctor.objects.create(firstname="Doc", lastname="Smith")
        self.room = Room.objects.create(name="Exam Room Search", room_type="examination")
        self.patient_a = Patient.objects.create(
            firstname="Alice", lastname="Brown", dateofbirth=None
        )
        self.patient_b = Patient.objects.create(
            firstname="Bob", lastname="Clark", dateofbirth=None
        )
        self.visit_a = Visit.objects.create(
            patientnumber=self.patient_a,
            visitdatetime="2026-01-10T10:00Z",
            duration=20,
            details="Alice visit",
            doctor=self.doctor,
            room=self.room,
        )
        self.visit_b = Visit.objects.create(
            patientnumber=self.patient_b,
            visitdatetime="2026-01-11T11:00Z",
            duration=30,
            details="Bob visit",
            doctor=self.doctor,
            room=self.room,
        )
        self.client.login(username="searcher", password="pass1234")

    def test_search_by_patient_firstname_returns_match(self):
        response = self.client.get("/visits/", {"q": "alice"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alice")
        self.assertNotContains(response, "Bob")

    def test_search_by_patient_lastname_returns_match(self):
        response = self.client.get("/visits/", {"q": "Clark"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bob")
        self.assertNotContains(response, "Alice")

    def test_search_no_results_shows_empty_message(self):
        response = self.client.get("/visits/", {"q": "zzznomatch"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No visits found.")

    def test_delete_button_absent_in_visit_list(self):
        response = self.client.get("/visits/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "/visit/delete/")

    def test_delete_button_present_on_visit_edit_form(self):
        response = self.client.get(f"/visit/edit/{self.visit_a.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/visit/delete/{self.visit_a.pk}/")


class SaveRedirectAndMessageTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="clinician", password="pass1234")
        self.client.login(username="clinician", password="pass1234")

    def test_patient_create_redirects_to_list_with_success_message(self):
        response = self.client.post(
            "/patient/new/",
            {
                "firstname": "Anna",
                "lastname": "Blue",
                "medicalhistory": "No known conditions",
                "dateofbirth": "1990-01-01",
            },
            follow=True,
        )

        self.assertRedirects(response, "/patients/")
        self.assertContains(response, "Patient saved successfully.")

    def test_patient_edit_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            firstname="Lina",
            lastname="Gray",
            medicalhistory="Initial",
            dateofbirth="1985-05-05",
        )

        response = self.client.post(
            f"/patient/edit/{patient.pk}/",
            {
                "firstname": "Lina",
                "lastname": "Green",
                "medicalhistory": "Updated",
                "dateofbirth": "1985-05-05",
            },
            follow=True,
        )

        self.assertRedirects(response, "/patients/")
        self.assertContains(response, "Patient saved successfully.")

    def test_visit_create_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            firstname="Evan",
            lastname="White",
            medicalhistory="None",
            dateofbirth="1988-09-09",
        )
        doctor = Doctor.objects.create(firstname="Maya", lastname="Stone")
        room = Room.objects.create(name="Exam Room A", room_type="examination")

        response = self.client.post(
            "/visit/new/",
            {
                "patientnumber": patient.pk,
                "visitdatetime": "2026-03-20T10:30",
                "duration": 30,
                "details": "Routine follow-up",
                "doctor": doctor.pk,
                "room": room.pk,
            },
            follow=True,
        )

        self.assertRedirects(response, "/visits/")
        self.assertContains(response, "Visit saved successfully.")

    def test_visit_edit_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            firstname="Nora",
            lastname="Black",
            medicalhistory="Mild hypertension",
            dateofbirth="1979-12-12",
        )
        doctor = Doctor.objects.create(firstname="Iris", lastname="Shaw")
        room = Room.objects.create(name="Exam Room B", room_type="examination")
        visit = Visit.objects.create(
            patientnumber=patient,
            visitdatetime="2026-03-20T09:00Z",
            duration=20,
            details="Initial note",
            doctor=doctor,
            room=room,
        )

        response = self.client.post(
            f"/visit/edit/{visit.pk}/",
            {
                "patientnumber": patient.pk,
                "visitdatetime": "2026-03-20T11:00",
                "duration": 45,
                "details": "Updated note",
                "doctor": doctor.pk,
                "room": room.pk,
            },
            follow=True,
        )

        self.assertRedirects(response, "/visits/")
        self.assertContains(response, "Visit saved successfully.")

    def test_visit_edit_form_prefills_visit_datetime(self):
        patient = Patient.objects.create(
            firstname="Luca",
            lastname="Stone",
            medicalhistory="N/A",
            dateofbirth="1991-04-04",
        )
        doctor = Doctor.objects.create(firstname="Emma", lastname="Hill")
        room = Room.objects.create(name="Exam Room C", room_type="examination")
        visit = Visit.objects.create(
            patientnumber=patient,
            visitdatetime="2026-03-20T09:00+02:00",
            duration=20,
            details="Initial note",
            doctor=doctor,
            room=room,
        )

        response = self.client.get(f"/visit/edit/{visit.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-03-20T09:00"')

    def test_patient_delete_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            firstname="Delete",
            lastname="Patient",
            medicalhistory="Initial",
            dateofbirth="1980-01-01",
        )

        response = self.client.post(
            f"/patient/delete/{patient.pk}/",
            follow=True,
        )

        self.assertRedirects(response, "/patients/")
        self.assertContains(response, "Patient deleted successfully.")
        self.assertFalse(Patient.objects.filter(pk=patient.pk).exists())

    def test_visit_delete_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            firstname="Delete",
            lastname="Visit",
            medicalhistory="Initial",
            dateofbirth="1980-01-01",
        )
        doctor = Doctor.objects.create(firstname="Noah", lastname="Lake")
        room = Room.objects.create(name="Exam Room D", room_type="examination")
        visit = Visit.objects.create(
            patientnumber=patient,
            visitdatetime="2026-03-20T09:00Z",
            duration=20,
            details="Delete me",
            doctor=doctor,
            room=room,
        )

        response = self.client.post(
            f"/visit/delete/{visit.pk}/",
            follow=True,
        )

        self.assertRedirects(response, "/visits/")
        self.assertContains(response, "Visit deleted successfully.")
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())


class RoomModelTest(TestCase):
    def test_room_str_returns_name_with_type(self):
        room = Room(name="Cardiology A", location="Floor 3")
        self.assertEqual(str(room), "examination Cardiology A")

    def test_room_location_optional(self):
        room = Room.objects.create(name="102")
        self.assertEqual(room.location, "")

    def test_visit_can_be_created_with_room(self):
        patient = Patient.objects.create(
            firstname="Tom", lastname="Hill", dateofbirth=None
        )
        doctor = Doctor.objects.create(firstname="Sara", lastname="Reed")
        room = Room.objects.create(name="101", location="Wing B")
        visit = Visit.objects.create(
            patientnumber=patient,
            visitdatetime="2026-03-21T09:00Z",
            duration=15,
            details="Check-up",
            doctor=doctor,
            room=room,
        )
        self.assertEqual(visit.room, room)

    def test_visit_room_mandatory(self):
        from django.db.utils import IntegrityError

        patient = Patient.objects.create(
            firstname="Sue", lastname="Cole", dateofbirth=None
        )
        doctor = Doctor.objects.create(firstname="Ben", lastname="Ford")
        with self.assertRaises(IntegrityError):
            Visit.objects.create(
                patientnumber=patient,
                visitdatetime="2026-03-21T10:00Z",
                duration=20,
                details="No room assigned",
                doctor=doctor,
            )


class PatientFormTest(TestCase):
    def test_patient_form_uses_expected_fields(self):
        form = PatientForm()
        self.assertEqual(
            list(form.fields.keys()),
            ["firstname", "lastname", "medicalhistory", "dateofbirth"],
        )

    def test_patient_form_template_renders_expected_inputs(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        User.objects.create_user(username="doctor2", password="pass1234")

        self.client.login(username="doctor2", password="pass1234")
        response = self.client.get("/patient/new/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="id_firstname"')
        self.assertContains(response, 'id="id_lastname"')
        self.assertContains(response, 'id="id_medicalhistory"')
        self.assertContains(response, 'id="id_dateofbirth"')


class BedModelTest(TestCase):
    def test_bed_str_includes_label_and_room(self):
        room = Room.objects.create(name="Ward A", location="Floor 1", room_type="ward")
        bed = Bed.objects.create(label="Bed 1", room=room)
        self.assertEqual(str(bed), "Bed 1 (Ward A)")

    def test_bed_linked_to_ward_room(self):
        room = Room.objects.create(name="Ward B", location="Floor 2", room_type="ward")
        bed = Bed.objects.create(label="Bed 2", room=room)
        self.assertEqual(bed.room, room)
        self.assertEqual(bed.room.room_type, "ward")


class AdmissionModelTest(TestCase):
    def test_admission_str(self):
        patient = Patient.objects.create(
            firstname="Zoe", lastname="Adams", dateofbirth=None
        )
        doctor = Doctor.objects.create(firstname="Amy", lastname="Tan")
        room = Room.objects.create(name="Ward C", room_type="ward")
        bed = Bed.objects.create(label="C-1", room=room)
        admission = Admission.objects.create(
            patient=patient,
            doctor=doctor,
            bed=bed,
            admission_date="2026-04-01T08:00Z",
            reason="Observation",
        )
        self.assertIn("Zoe", str(admission))
        self.assertIn("Adams", str(admission))

    def test_admission_discharge_and_duration_auto_computed(self):
        patient = Patient.objects.create(
            firstname="Eve", lastname="King", dateofbirth=None
        )
        ward = Room.objects.create(name="Ward E", room_type="ward")
        bed = Bed.objects.create(label="E-1", room=ward)
        admission = Admission.objects.create(
            patient=patient,
            bed=bed,
            admission_date="2026-04-02T09:00Z",
        )
        self.assertEqual(admission.duration, 12)
        self.assertIsNotNone(admission.discharge_date)


class RoomTypeTest(TestCase):
    def test_room_default_type_is_examination(self):
        room = Room.objects.create(name="E-101")
        self.assertEqual(room.room_type, "examination")

    def test_room_type_ward(self):
        room = Room.objects.create(name="W-201", room_type="ward")
        self.assertEqual(room.room_type, "ward")


class AdmissionFormTest(TestCase):
    def test_admission_form_uses_expected_fields(self):
        form = AdmissionForm()
        self.assertEqual(
            list(form.fields.keys()),
            [
                "patient",
                "doctor",
                "bed",
                "admission_date",
                "duration",
                "discharge_date",
                "reason",
                "notes",
            ],
        )

    def test_admission_form_bed_queryset_includes_ward_beds(self):
        ward = Room.objects.create(name="Ward X", room_type="ward")
        bed = Bed.objects.create(label="X-1", room=ward)
        form = AdmissionForm()
        self.assertIn(bed, form.fields["bed"].queryset)


class AdmissionViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="ward_nurse", password="pass1234")
        self.client.login(username="ward_nurse", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Mark", lastname="West", dateofbirth=None
        )
        self.doctor = Doctor.objects.create(firstname="Lisa", lastname="Park")
        self.ward = Room.objects.create(name="Ward D", room_type="ward")
        self.bed = Bed.objects.create(label="D-1", room=self.ward)

    def test_admission_list_requires_login(self):
        self.client.logout()
        response = self.client.get("/admissions/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_admission_list_renders(self):
        Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-05T10:00Z",
            reason="Chest pain",
        )
        response = self.client.get("/admissions/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark")

    def test_admission_create_redirects_with_message(self):
        response = self.client.post(
            "/admission/new/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-04-05T10:00",
                "reason": "Post-op monitoring",
            },
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        self.assertContains(response, "Admission saved successfully.")

    def test_admission_edit_redirects_with_message(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-05T10:00Z",
            reason="Initial",
        )
        response = self.client.post(
            f"/admission/edit/{admission.pk}/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-04-05T10:00",
                "reason": "Updated reason",
            },
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        self.assertContains(response, "Admission saved successfully.")

    def test_admission_edit_form_prefills_datetime_fields(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-05T10:00+03:00",
            discharge_date="2026-04-06T12:30+03:00",
            reason="Initial",
        )
        response = self.client.get(f"/admission/edit/{admission.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-04-05T10:00"')
        self.assertContains(response, 'value="2026-04-06T12:30"')

    def test_admission_delete_redirects_with_message(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-05T10:00Z",
            reason="Delete me",
        )
        response = self.client.post(
            f"/admission/delete/{admission.pk}/",
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        self.assertContains(response, "Admission deleted successfully.")
        self.assertFalse(Admission.objects.filter(pk=admission.pk).exists())

    def test_admission_search_by_patient_name(self):
        other_patient = Patient.objects.create(
            firstname="Nora", lastname="East", dateofbirth=None
        )
        Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-05T10:00Z",
            reason="A",
        )
        Admission.objects.create(
            patient=other_patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-06T10:00Z",
            reason="B",
        )
        response = self.client.get("/admissions/", {"q": "Mark"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark")
        self.assertNotContains(response, "Nora")

    def test_delete_button_present_on_admission_edit(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-05T10:00Z",
            reason="Check",
        )
        response = self.client.get(f"/admission/edit/{admission.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/admission/delete/{admission.pk}/")


class BillModelTest(TestCase):
    def test_total_cost_adds_fixed_and_additional_costs(self):
        patient = Patient.objects.create(
            firstname="Bill", lastname="Patient", dateofbirth=None
        )
        code = ConsultationCode.objects.create(
            code="CONS-100", description="Consultation", fixed_cost="120.00"
        )
        room = Room.objects.create(name="Exam Bill 1", room_type="examination")
        visit = Visit.objects.create(
            patientnumber=patient,
            visitdatetime="2026-04-07T09:00Z",
            room=room,
        )
        bill = Bill.objects.create(
            patient=patient,
            visit=visit,
            consultation_code=code,
            additional_cost="15.50",
        )

        self.assertEqual(str(bill.total_cost), "135.50")

    def test_bill_requires_exactly_one_encounter(self):
        patient = Patient.objects.create(
            firstname="Bill", lastname="Patient", dateofbirth=None
        )
        code = ConsultationCode.objects.create(
            code="CONS-200", description="Echo", fixed_cost="80.00"
        )
        room = Room.objects.create(name="Exam Bill 2", room_type="examination")
        visit = Visit.objects.create(
            patientnumber=patient,
            visitdatetime="2026-04-07T09:00Z",
            room=room,
        )
        ward = Room.objects.create(name="Ward Bill 1", room_type="ward")
        bed = Bed.objects.create(label="B-Bill-1", room=ward)
        admission = Admission.objects.create(
            patient=patient,
            bed=bed,
            admission_date="2026-04-07T10:00Z",
        )
        bill = Bill(
            patient=patient,
            visit=visit,
            admission=admission,
            consultation_code=code,
        )

        with self.assertRaises(ValidationError):
            bill.full_clean()


class BillingViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="billing", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Paula", lastname="Price", dateofbirth=None
        )
        self.other_patient = Patient.objects.create(
            firstname="Oscar", lastname="Other", dateofbirth=None
        )
        self.doctor = Doctor.objects.create(firstname="Nina", lastname="Hart")
        self.room = Room.objects.create(name="Exam Billing", room_type="examination")
        self.ward = Room.objects.create(name="Ward Billing", room_type="ward")
        self.bed = Bed.objects.create(label="WB-1", room=self.ward)
        self.visit = Visit.objects.create(
            patientnumber=self.patient,
            doctor=self.doctor,
            room=self.room,
            visitdatetime="2026-04-07T09:00Z",
        )
        self.admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date="2026-04-07T12:00Z",
        )
        self.consultation_code = ConsultationCode.objects.create(
            code="CONS-300",
            description="Follow-up",
            fixed_cost="200.00",
        )
        self.client.login(username="billing", password="pass1234")

    def test_bill_list_requires_login(self):
        self.client.logout()
        response = self.client.get("/bills/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_bill_create_for_visit_redirects_with_message(self):
        response = self.client.post(
            "/bill/new/",
            {
                "patient": self.patient.pk,
                "visit": self.visit.pk,
                "consultation_code": self.consultation_code.pk,
                "additional_cost": "25.00",
            },
            follow=True,
        )

        self.assertRedirects(response, "/bills/")
        self.assertContains(response, "Bill saved successfully.")
        self.assertTrue(
            Bill.objects.filter(visit=self.visit, patient=self.patient).exists()
        )

    def test_bill_list_filters_by_patient(self):
        Bill.objects.create(
            patient=self.patient,
            visit=self.visit,
            consultation_code=self.consultation_code,
            additional_cost="25.00",
        )
        other_room = Room.objects.create(name="Exam Other", room_type="examination")
        other_visit = Visit.objects.create(
            patientnumber=self.other_patient,
            room=other_room,
            visitdatetime="2026-04-08T09:00Z",
        )
        Bill.objects.create(
            patient=self.other_patient,
            visit=other_visit,
            consultation_code=self.consultation_code,
            additional_cost="10.00",
        )

        response = self.client.get("/bills/", {"patient": self.patient.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Paula Price")
        self.assertNotContains(response, "Oscar Other")

    def test_patient_views_link_to_bills_and_show_patient_billing(self):
        bill = Bill.objects.create(
            patient=self.patient,
            admission=self.admission,
            consultation_code=self.consultation_code,
            additional_cost="50.00",
        )

        patient_list_response = self.client.get("/patients/")
        self.assertContains(patient_list_response, f"/bills/?patient={self.patient.pk}")

        patient_edit_response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertEqual(patient_edit_response.status_code, 200)
        self.assertContains(patient_edit_response, bill.consultation_code.code)
        self.assertContains(patient_edit_response, "250.00")

    def test_encounter_forms_link_to_filtered_bill_pages(self):
        visit_response = self.client.get(f"/visit/edit/{self.visit.pk}/")
        self.assertContains(visit_response, f"/bills/?visit={self.visit.pk}")
        self.assertContains(visit_response, f"/bill/new/?visit={self.visit.pk}")

        admission_response = self.client.get(f"/admission/edit/{self.admission.pk}/")
        self.assertContains(
            admission_response, f"/bills/?admission={self.admission.pk}"
        )
        self.assertContains(
            admission_response, f"/bill/new/?admission={self.admission.pk}"
        )


class ClinicalMeasurementModelTest(TestCase):
    def setUp(self):
        self.patient = Patient.objects.create(
            firstname="Test", lastname="Patient", dateofbirth=None
        )
        self.patient2 = Patient.objects.create(
            firstname="Test2", lastname="Patient2", dateofbirth=None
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
            firstname="Meas", lastname="Patient", dateofbirth=None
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

    def test_patient_edit_includes_measurements_link(self):
        self._login()
        response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/patient/{self.patient.pk}/measurements/")


class EncounterSchedulingModelTest(TestCase):
    def setUp(self):
        self.patient1 = Patient.objects.create(
            firstname="John", lastname="Doe", dateofbirth=None
        )
        self.patient2 = Patient.objects.create(
            firstname="Jane", lastname="Smith", dateofbirth=None
        )
        self.doctor1 = Doctor.objects.create(firstname="Doctor", lastname="One")
        self.doctor2 = Doctor.objects.create(firstname="Doctor", lastname="Two")
        self.exam_room1 = Room.objects.create(name="Exam 1", room_type="examination")
        self.exam_room2 = Room.objects.create(name="Exam 2", room_type="examination")
        self.ward = Room.objects.create(name="Ward A", room_type="ward")
        self.bed1 = Bed.objects.create(label="Bed A-1", room=self.ward)
        self.bed2 = Bed.objects.create(label="Bed A-2", room=self.ward)

    def test_visit_creation_creates_encounter(self):
        visit = Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
        )
        self.assertTrue(hasattr(visit, "encounter"))
        self.assertEqual(visit.encounter.room, self.exam_room1)
        self.assertEqual(visit.encounter.encounter_type, "visit")
        self.assertEqual(visit.encounter.patient, self.patient1)
        self.assertEqual(visit.encounter.doctor, self.doctor1)
        self.assertIn(visit.encounter, self.exam_room1.encounters.all())

    def test_admission_creation_creates_encounter(self):
        admission = Admission.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date="2026-06-01T08:00Z",
            duration=12,
        )
        self.assertTrue(hasattr(admission, "encounter"))
        self.assertEqual(admission.encounter.room, self.ward)
        self.assertEqual(admission.encounter.bed, self.bed1)
        self.assertEqual(admission.encounter.encounter_type, "admission")
        self.assertEqual(admission.duration, 12)
        self.assertIn(admission.encounter, self.ward.encounters.all())

    def test_cascade_delete_visit_deletes_encounter(self):
        visit = Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
        )
        encounter_pk = visit.encounter.pk
        visit.delete()
        self.assertFalse(Encounter.objects.filter(pk=encounter_pk).exists())

    def test_cascade_delete_admission_deletes_encounter(self):
        admission = Admission.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date="2026-06-01T08:00Z",
        )
        encounter_pk = admission.encounter.pk
        admission.delete()
        self.assertFalse(Encounter.objects.filter(pk=encounter_pk).exists())

    def test_examination_room_overlap_prevention(self):
        Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
            details="First visit",
        )
        overlapping_visit = Visit(
            patientnumber=self.patient2,
            doctor=self.doctor2,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:15Z",
            duration=30,
            details="Overlapping visit",
        )
        with self.assertRaises(ValidationError) as cm:
            overlapping_visit.full_clean()
        self.assertIn("room", cm.exception.message_dict)

    def test_different_examination_rooms_allowed_simultaneously(self):
        Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
            details="First visit",
        )
        second_visit = Visit(
            patientnumber=self.patient2,
            doctor=self.doctor2,
            room=self.exam_room2,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
            details="Second visit",
        )
        second_visit.full_clean()
        second_visit.save()
        self.assertEqual(Encounter.objects.count(), 2)

    def test_ward_bed_overlap_prevention(self):
        Admission.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date="2026-06-01T08:00Z",
            duration=12,
            reason="Observation",
        )
        overlapping_adm = Admission(
            patient=self.patient2,
            doctor=self.doctor2,
            bed=self.bed1,
            admission_date="2026-06-01T12:00Z",
            duration=12,
            reason="Observation",
        )
        with self.assertRaises(ValidationError) as cm:
            overlapping_adm.full_clean()
        self.assertIn("bed", cm.exception.message_dict)

    def test_ward_different_beds_allowed_simultaneously(self):
        Admission.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date="2026-06-01T08:00Z",
            duration=12,
            reason="Observation",
        )
        second_adm = Admission(
            patient=self.patient2,
            doctor=self.doctor2,
            bed=self.bed2,
            admission_date="2026-06-01T08:00Z",
            duration=12,
            reason="Observation",
        )
        second_adm.full_clean()
        second_adm.save()
        self.assertEqual(self.ward.encounters.count(), 2)

    def test_doctor_overlap_prevention_across_visits(self):
        Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
            details="First visit",
        )
        conflicting_visit = Visit(
            patientnumber=self.patient2,
            doctor=self.doctor1,
            room=self.exam_room2,
            visitdatetime="2026-06-01T10:15Z",
            duration=30,
            details="Conflicting visit",
        )
        with self.assertRaises(ValidationError) as cm:
            conflicting_visit.full_clean()
        self.assertIn("doctor", cm.exception.message_dict)

    def test_doctor_overlap_prevention_across_visit_and_admission(self):
        Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=60,
            details="First visit",
        )
        conflicting_adm = Admission(
            patient=self.patient2,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date="2026-06-01T10:30Z",
            duration=12,
            reason="Observation",
        )
        with self.assertRaises(ValidationError) as cm:
            conflicting_adm.full_clean()
        self.assertIn("doctor", cm.exception.message_dict)

    def test_patient_overlap_prevention(self):
        Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
            details="First visit",
        )
        conflicting_visit = Visit(
            patientnumber=self.patient1,
            doctor=self.doctor2,
            room=self.exam_room2,
            visitdatetime="2026-06-01T10:15Z",
            duration=30,
            details="Conflicting visit",
        )
        with self.assertRaises(ValidationError) as cm:
            conflicting_visit.full_clean()
        self.assertIn("patientnumber", cm.exception.message_dict)

    def test_editing_own_encounter_no_false_conflict(self):
        visit = Visit.objects.create(
            patientnumber=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
            details="Original",
        )
        visit.details = "Updated note"
        visit.full_clean()
        visit.save()
        self.assertEqual(visit.details, "Updated note")


class EncounterSchedulingFormViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="scheduler", password="pass1234")
        self.client.login(username="scheduler", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Mark", lastname="Ruffalo", dateofbirth=None
        )
        self.doctor = Doctor.objects.create(firstname="Strange", lastname="Stephen")
        self.exam_room = Room.objects.create(name="Sanctum Exam", room_type="examination")
        self.ward = Room.objects.create(name="Sanctum Ward", room_type="ward")
        self.bed = Bed.objects.create(label="Bed-1", room=self.ward)

    def test_admission_form_computes_discharge_when_omitted(self):
        response = self.client.post(
            "/admission/new/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-07-01T10:00",
                "duration": 24,
                "reason": "Observation",
            },
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        admission = Admission.objects.latest("pk")
        self.assertEqual(admission.duration, 24)
        discharge_date = admission.discharge_date
        if discharge_date is not None:
            self.assertEqual(
                timezone.localtime(discharge_date).strftime("%Y-%m-%dT%H:%M"),
                "2026-07-02T10:00",
            )

    def test_admission_form_computes_duration_when_discharge_provided(self):
        response = self.client.post(
            "/admission/new/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-07-01T10:00",
                "discharge_date": "2026-07-01T18:00",
                "reason": "Observation",
            },
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        admission = Admission.objects.latest("pk")
        self.assertEqual(admission.duration, 8)

    def test_visit_form_displays_overlap_error(self):
        Visit.objects.create(
            patientnumber=self.patient,
            doctor=self.doctor,
            room=self.exam_room,
            visitdatetime="2026-07-01T10:00+03:00",
            duration=30,
        )
        # Attempt to book another visit in the same room and same time
        response = self.client.post(
            "/visit/new/",
            {
                "patientnumber": self.patient.pk,
                "doctor": self.doctor.pk,
                "room": self.exam_room.pk,
                "visitdatetime": "2026-07-01T10:15",
                "duration": 30,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "already booked")


class ScheduleViewTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="planner", password="pass1234")
        self.client.login(username="planner", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Sam", lastname="Day", dateofbirth=None
        )
        self.doctor = Doctor.objects.create(firstname="Alice", lastname="Wren")
        self.room = Room.objects.create(name="Schedule Room", room_type="examination")
        self.visit = Visit.objects.create(
            patientnumber=self.patient,
            doctor=self.doctor,
            room=self.room,
            visitdatetime="2026-06-01T10:00Z",
            duration=30,
        )

    def test_schedule_view_requires_login(self):
        self.client.logout()
        response = self.client.get("/schedule/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_schedule_view_renders_calendar(self):
        response = self.client.get("/schedule/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "schedule-calendar")
        self.assertContains(response, "/schedule/events/")

    def test_events_view_requires_login(self):
        self.client.logout()
        response = self.client.get("/schedule/events/")
        self.assertEqual(response.status_code, 302)

    def test_events_view_returns_events_in_window(self):
        response = self.client.get(
            "/schedule/events/",
            {"start": "2026-06-01T00:00:00Z", "end": "2026-06-02T00:00:00Z"},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data), 1)
        event = data[0]
        self.assertEqual(event["id"], f"encounter-{self.visit.encounter.pk}")
        self.assertEqual(event["extendedProps"]["visit_id"], self.visit.pk)
        self.assertEqual(event["extendedProps"]["room"], "Schedule Room")

    def test_events_view_filters_outside_window(self):
        response = self.client.get(
            "/schedule/events/",
            {"start": "2026-07-01T00:00:00Z", "end": "2026-07-02T00:00:00Z"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_events_view_filters_by_doctor_resource(self):
        other_doctor = Doctor.objects.create(firstname="Bob", lastname="Other")
        other_room = Room.objects.create(name="Other Room", room_type="examination")
        Visit.objects.create(
            patientnumber=self.patient,
            doctor=other_doctor,
            room=other_room,
            visitdatetime="2026-06-01T11:00Z",
            duration=30,
        )
        response = self.client.get(
            "/schedule/events/",
            {
                "start": "2026-06-01T00:00:00Z",
                "end": "2026-06-02T00:00:00Z",
                "resource": f"doctor:{self.doctor.pk}",
            },
        )
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["extendedProps"]["visit_id"], self.visit.pk)


class SchedulePrefillTest(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="planner2", password="pass1234")
        self.client.login(username="planner2", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Pat", lastname="Prefill", dateofbirth=None
        )
        self.doctor = Doctor.objects.create(firstname="Doc", lastname="Prefill")
        self.room = Room.objects.create(name="Prefill Room", room_type="examination")
        self.ward = Room.objects.create(name="Prefill Ward", room_type="ward")
        self.bed = Bed.objects.create(label="P-1", room=self.ward)

    def test_visit_create_prefills_datetime_and_resources(self):
        response = self.client.get(
            "/visit/new/",
            {
                "patient": self.patient.pk,
                "visitdatetime": "2026-09-22T10:00",
                "room": self.room.pk,
                "doctor": self.doctor.pk,
                "duration": 45,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-09-22T10:00"')
        self.assertContains(response, 'value="45"')

    def test_admission_create_prefills_datetime_and_resources(self):
        response = self.client.get(
            "/admission/new/",
            {
                "patient": self.patient.pk,
                "admission_date": "2026-09-22T08:00",
                "bed": self.bed.pk,
                "doctor": self.doctor.pk,
                "duration": 24,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-09-22T08:00"')
        self.assertContains(response, 'value="24"')


class FormFieldPartialTest(TestCase):
    """FormControlMixin widget classes and the includes/form_field.html partial."""

    class SampleForm(FormControlMixin, forms.Form):
        name = forms.CharField(help_text="Full name")
        heart_rate = forms.IntegerField(required=False)
        color = forms.ChoiceField(choices=[("r", "Red"), ("g", "Green")])
        consent = forms.BooleanField(required=False, label="Consent given")
        token = forms.CharField(widget=forms.HiddenInput(), required=False)

    def render(self, form, field_name, **extra):
        context = {"field": form[field_name], **extra}
        return render_to_string("includes/form_field.html", context)

    def test_widget_classes_by_type(self):
        form = self.SampleForm()
        self.assertEqual(form.fields["name"].widget.attrs["class"], "form-control")
        self.assertEqual(form.fields["color"].widget.attrs["class"], "form-select")
        self.assertEqual(form.fields["consent"].widget.attrs["class"], "form-check-input")
        self.assertNotIn("class", form.fields["token"].widget.attrs)

    def test_model_form_selects_use_form_select(self):
        form = VisitForm()
        self.assertIn("form-select", form.fields["doctor"].widget.attrs["class"])
        self.assertNotIn("form-control", form.fields["doctor"].widget.attrs["class"])

    def test_is_invalid_added_only_to_fields_with_errors(self):
        form = self.SampleForm(data={"name": "", "heart_rate": "fast", "color": "r"})
        self.assertFalse(form.is_valid())
        form.full_clean()  # re-validating must not duplicate the class
        self.assertEqual(form.fields["name"].widget.attrs["class"], "form-control is-invalid")
        self.assertIn("is-invalid", form.fields["heart_rate"].widget.attrs["class"])
        self.assertNotIn("is-invalid", form.fields["color"].widget.attrs["class"])

    def test_classes_not_shared_between_form_instances(self):
        self.SampleForm(data={"name": ""}).is_valid()
        self.assertNotIn("is-invalid", self.SampleForm().fields["name"].widget.attrs["class"])

    def test_partial_renders_label_required_marker_and_help_text(self):
        html = self.render(self.SampleForm(), "name")
        self.assertIn('<label class="form-label" for="id_name">', html)
        self.assertIn('aria-hidden="true">*</span>', html)
        self.assertIn('<div class="form-text" id="id_name_helptext">Full name</div>', html)
        self.assertIn('aria-describedby="id_name_helptext"', html)

    def test_partial_renders_error_under_field(self):
        form = self.SampleForm(data={"name": "", "color": "r"})
        form.is_valid()
        html = self.render(form, "name")
        self.assertIn('class="form-control is-invalid"', html)
        self.assertIn('<div class="invalid-feedback d-block">This field is required.</div>', html)
        self.assertLess(html.index('id="id_name"'), html.index("invalid-feedback"))

    def test_partial_renders_suffix_in_input_group(self):
        html = self.render(self.SampleForm(), "heart_rate", suffix="bpm")
        self.assertIn('<div class="input-group has-validation">', html)
        self.assertIn('<span class="input-group-text">bpm</span>', html)
        self.assertNotIn('aria-hidden="true">*</span>', html)  # optional field

    def test_partial_renders_checkbox_as_form_check(self):
        html = self.render(self.SampleForm(), "consent")
        self.assertIn('<div class="form-check">', html)
        self.assertIn('<label class="form-check-label" for="id_consent">Consent given</label>', html)

    def test_partial_renders_hidden_field_bare(self):
        html = self.render(self.SampleForm(), "token").strip()
        self.assertTrue(html.startswith('<input type="hidden"'))
        self.assertNotIn("mb-3", html)

    def test_partial_wrapper_class(self):
        html = self.render(self.SampleForm(), "name", wrapper_class="col-md-6")
        self.assertIn('<div class="mb-3 col-md-6">', html)


class FormTemplatesRenderTest(TestCase):
    """Form pages render fields via the Bootstrap partials (#54)."""

    def setUp(self):
        User = get_user_model()
        User.objects.create_user(username="styler", password="pass1234")
        self.client.login(username="styler", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Fay", lastname="Form", dateofbirth=None
        )

    def test_no_template_uses_as_p(self):
        from pathlib import Path

        from django.conf import settings

        offenders = [
            str(path.relative_to(settings.BASE_DIR))
            for path in Path(settings.BASE_DIR).rglob("templates/**/*.html")
            if re.search(r"\.as_(p|table|ul)\b", path.read_text())
        ]
        self.assertEqual(offenders, [])

    def test_visit_form_shows_field_errors_under_fields(self):
        response = self.client.post("/visit/new/", {"duration": "abc"})
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        # Patient search input is flagged and its error follows it.
        self.assertRegex(html, r'id="patient-search"[^>]*class="form-control is-invalid"')
        duration_input = html.index('id="id_duration"')
        self.assertIn("is-invalid", html[html.rindex("<input", 0, duration_input):duration_input + 40])
        self.assertIn("invalid-feedback d-block", html[duration_input:duration_input + 400])

    def test_measurement_form_uses_partial(self):
        response = self.client.get("/measurement/new/", {"patient": self.patient.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<div class="mb-3 col-md-3">')
        self.assertContains(response, '<label class="form-label" for="id_systolic_bp">')

    def test_every_form_field_is_rendered(self):
        """Templates that lay fields out explicitly must not drop any field."""
        from .forms import BillForm, MedicationEntryForm

        plan = MedicationPlan.objects.create(patient=self.patient)
        pages = [
            ("/patient/new/", PatientForm),
            ("/visit/new/", VisitForm),
            ("/admission/new/", AdmissionForm),
            ("/bill/new/", BillForm),
            (f"/measurement/new/?patient={self.patient.pk}", ClinicalMeasurementForm),
            (f"/medication-entry/new/?plan={plan.pk}", MedicationEntryForm),
        ]
        for url, form_class in pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                for name in form_class.base_fields:
                    self.assertContains(response, f'name="{name}"', count=1)

    def test_bill_form_selects_use_form_select(self):
        response = self.client.get("/bill/new/")
        self.assertContains(response, 'class="form-select"')


class FormUnitSuffixTest(TestCase):
    """Units render as input-group add-ons from the form's field_suffixes (#54)."""

    def setUp(self):
        User = get_user_model()
        User.objects.create_user(username="units", password="pass1234")
        self.client.login(username="units", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Uma", lastname="Unit", dateofbirth=None
        )

    @staticmethod
    def _field_html(html, field_id):
        """The markup of one rendered form_field.html block."""
        start = html.rindex('<div class="mb-3', 0, html.index(f'id="{field_id}"'))
        end = html.find('<div class="mb-3', start + 1)
        return html[start:end if end != -1 else None]

    def test_measurement_units_are_suffixes_not_labels(self):
        response = self.client.get("/measurement/new/", {"patient": self.patient.pk})
        html = response.content.decode()
        systolic = self._field_html(html, "id_systolic_bp")
        self.assertRegex(systolic, r'<label class="form-label" for="id_systolic_bp">\s*Systolic BP\s*</label>')
        self.assertIn('<span class="input-group-text">mmHg</span>', systolic)
        self.assertIn('<span class="input-group-text">bpm</span>', self._field_html(html, "id_heart_rate"))
        self.assertIn('<span class="input-group-text">kg/m²</span>', html)  # BMI display
        self.assertNotIn("input-group", self._field_html(html, "id_notes"))

    def test_duration_suffixes(self):
        visit_html = self.client.get("/visit/new/").content.decode()
        self.assertIn('<span class="input-group-text">min</span>', self._field_html(visit_html, "id_duration"))
        admission_html = self.client.get("/admission/new/").content.decode()
        self.assertIn('<span class="input-group-text">h</span>', self._field_html(admission_html, "id_duration"))

    def test_units_and_labels_translated_to_romanian(self):
        from django.utils import translation

        # LocaleMiddleware leaves the request language active on this thread;
        # reset it so later tests aren't rendered in Romanian.
        self.addCleanup(translation.deactivate)
        self.client.cookies["django_language"] = "ro"
        response = self.client.get("/measurement/new/", {"patient": self.patient.pk})
        self.assertContains(response, "TA sistolică")
        self.assertContains(response, '<span class="input-group-text">resp/min</span>')
        self.assertContains(response, "IMC")


class LocalTimeZoneDisplayTest(TestCase):
    """Times display in Europe/Bucharest (settings.TIME_ZONE), across DST."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="tzuser", password="pass1234")
        self.client.login(username="tzuser", password="pass1234")
        self.patient = Patient.objects.create(
            firstname="Tia", lastname="Zone", dateofbirth=None
        )
        self.other_patient = Patient.objects.create(
            firstname="Otto", lastname="Zone", dateofbirth=None
        )
        self.doctor = Doctor.objects.create(firstname="Dana", lastname="Clock")
        self.room = Room.objects.create(name="TZ Room", room_type="examination")

    def _visit(self, when, **kwargs):
        return Visit.objects.create(
            patientnumber=kwargs.get("patient", self.patient),
            doctor=self.doctor,
            room=self.room,
            visitdatetime=when,
            duration=30,
        )

    def test_str_uses_local_time_in_summer(self):
        # 07:00 UTC is 10:00 EEST (UTC+3).
        visit = self._visit("2026-06-01T07:00Z")
        self.assertIn("2026-06-01 10:00", str(visit))
        self.assertIn("(2026-06-01 10:00 to 10:30)", str(visit.encounter))

    def test_str_uses_local_time_in_winter(self):
        # 08:00 UTC is 10:00 EET (UTC+2).
        visit = self._visit("2026-12-01T08:00Z")
        self.assertIn("2026-12-01 10:00", str(visit))
        self.assertIn("(2026-12-01 10:00 to 10:30)", str(visit.encounter))

    def test_conflict_message_uses_local_time(self):
        self._visit("2026-06-01T07:00Z")
        clashing = Visit(
            patientnumber=self.other_patient,
            doctor=self.doctor,
            room=self.room,
            visitdatetime="2026-06-01T07:15Z",
            duration=30,
        )
        with self.assertRaises(ValidationError) as ctx:
            clashing.clean()
        self.assertIn("from 2026-06-01 10:00 to 10:30", str(ctx.exception))

    def test_events_feed_uses_local_wall_time(self):
        visit = self._visit("2026-06-01T07:00Z")
        response = self.client.get(
            "/schedule/events/",
            {"start": "2026-06-01T00:00:00", "end": "2026-06-02T00:00:00"},
        )
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], f"encounter-{visit.encounter.pk}")
        self.assertEqual(data[0]["start"], "2026-06-01T10:00:00")
        self.assertEqual(data[0]["end"], "2026-06-01T10:30:00")

    def test_events_window_naive_bounds_are_local(self):
        # 22:30 UTC on May 31 is 01:30 local on June 1: inside the local day.
        self._visit("2026-05-31T22:30Z")
        response = self.client.get(
            "/schedule/events/",
            {"start": "2026-06-01T00:00:00", "end": "2026-06-02T00:00:00"},
        )
        self.assertEqual(len(response.json()), 1)

    def test_naive_prefill_is_local_time(self):
        response = self.client.get("/visit/new/", {"visitdatetime": "2026-06-01T10:00"})
        self.assertContains(response, 'value="2026-06-01T10:00"')

    def test_invalid_query_datetime_is_ignored(self):
        response = self.client.get("/schedule/events/", {"start": "2026-13-45T99:00"})
        self.assertEqual(response.status_code, 200)


class BillPaymentTests(TestCase):
    """Payment status, invoice numbers and the paid-bill report (#68)."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cashier", password="pass1234"
        )
        self.patient = Patient.objects.create(firstname="Petra", lastname="Pay")
        self.doc_a = Doctor.objects.create(firstname="Ana", lastname="Alpha")
        self.doc_b = Doctor.objects.create(firstname="Bob", lastname="Beta")
        self.room = Room.objects.create(name="Exam Pay", room_type="examination")
        self.ward = Room.objects.create(name="Ward Pay", room_type="ward")
        self.bed = Bed.objects.create(label="WP-1", room=self.ward)
        self.code = ConsultationCode.objects.create(
            code="PAY-1", description="Consult", fixed_cost="100.00"
        )
        self.client.login(username="cashier", password="pass1234")

    def _visit(self, doctor, hour):
        return Visit.objects.create(
            patientnumber=self.patient,
            doctor=doctor,
            room=self.room,
            visitdatetime=f"2026-04-07T{hour:02d}:00Z",
        )

    def _bill(self, doctor=None, extra="0.00", hour=8, **kwargs):
        return Bill.objects.create(
            patient=self.patient,
            visit=self._visit(doctor or self.doc_a, hour),
            consultation_code=self.code,
            additional_cost=extra,
            **kwargs,
        )

    # --- model ---------------------------------------------------------

    def test_new_bill_is_unpaid_with_sequential_invoice_number(self):
        first = self._bill(hour=8)
        second = self._bill(hour=9)
        self.assertEqual(first.status, Bill.STATUS_UNPAID)
        self.assertEqual(second.invoice_number, first.invoice_number + 1)
        self.assertEqual(first.currency, "RON")
        self.assertEqual(first.invoice_label, f"INV-{first.invoice_number:06d}")

    def test_invoice_numbers_are_never_reused_after_delete(self):
        first = self._bill(hour=8)
        last_number = first.invoice_number
        first.delete()
        second = self._bill(hour=9)
        self.assertGreater(second.invoice_number, last_number)
        self.assertEqual(InvoiceCounter.objects.get().last_value, second.invoice_number)

    def test_cancelled_bill_keeps_its_number(self):
        bill = self._bill()
        number = bill.invoice_number
        bill.cancel()
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)
        self.assertEqual(bill.invoice_number, number)

    def test_mark_paid_sets_payment_details(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CARD)
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        self.assertEqual(bill.payment_method, Bill.PAYMENT_CARD)
        self.assertIsNotNone(bill.paid_at)

    def test_mark_paid_rejects_invalid_method(self):
        bill = self._bill()
        with self.assertRaises(ValidationError):
            bill.mark_paid("bitcoin")

    def test_paid_bill_cannot_be_edited(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        bill.additional_cost = "50.00"
        with self.assertRaises(ValidationError):
            bill.save()
        bill.refresh_from_db()
        self.assertEqual(str(bill.additional_cost), "0.00")

    def test_paid_bill_cannot_go_back_to_unpaid(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        bill.status = Bill.STATUS_UNPAID
        with self.assertRaises(ValidationError):
            bill.save()

    def test_paid_bill_can_be_cancelled(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        bill.cancel()
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)

    def test_cancelled_bill_is_final(self):
        bill = self._bill()
        bill.cancel()
        bill.status = Bill.STATUS_UNPAID
        with self.assertRaises(ValidationError):
            bill.save()

    def test_unpaid_bill_can_still_be_edited(self):
        bill = self._bill()
        bill.additional_cost = "5.00"
        bill.save()
        bill.refresh_from_db()
        self.assertEqual(str(bill.additional_cost), "5.00")

    def test_full_clean_rejects_paid_without_method(self):
        bill = self._bill()
        bill.status = Bill.STATUS_PAID
        with self.assertRaises(ValidationError):
            bill.full_clean()

    def test_status_change_recorded_in_history(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        statuses = list(bill.history.order_by("history_id").values_list("status", flat=True))
        self.assertEqual(statuses, [Bill.STATUS_UNPAID, Bill.STATUS_PAID])

    # --- views ---------------------------------------------------------

    def test_edit_view_redirects_for_paid_bill(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.post(
            f"/bill/edit/{bill.pk}/",
            {
                "patient": self.patient.pk,
                "visit": bill.visit_id,
                "consultation_code": self.code.pk,
                "additional_cost": "99.00",
            },
            follow=True,
        )
        self.assertRedirects(response, "/bills/")
        self.assertContains(response, "Only unpaid bills can be changed.")
        bill.refresh_from_db()
        self.assertEqual(str(bill.additional_cost), "0.00")

    def test_delete_view_refuses_paid_bill(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        self.client.post(f"/bill/delete/{bill.pk}/")
        self.assertTrue(Bill.objects.filter(pk=bill.pk).exists())

    def test_pay_view_marks_bill_paid(self):
        bill = self._bill()
        response = self.client.post(
            f"/bill/pay/{bill.pk}/", {"payment_method": "transfer"}, follow=True
        )
        self.assertRedirects(response, "/bills/")
        self.assertContains(response, "Bill marked as paid.")
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        self.assertEqual(bill.payment_method, "transfer")

    def test_pay_view_requires_method(self):
        bill = self._bill()
        response = self.client.post(f"/bill/pay/{bill.pk}/", {"payment_method": ""})
        self.assertEqual(response.status_code, 200)
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_UNPAID)

    def test_cancel_view_cancels_paid_bill(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get(f"/bill/cancel/{bill.pk}/")
        self.assertContains(response, bill.invoice_label)
        self.client.post(f"/bill/cancel/{bill.pk}/")
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)

    def test_payment_views_require_login(self):
        bill = self._bill()
        self.client.logout()
        for url in (
            f"/bill/pay/{bill.pk}/",
            f"/bill/cancel/{bill.pk}/",
            "/bills/report/",
        ):
            response = self.client.post(url, {"payment_method": "cash"})
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/accounts/login/", response["Location"])
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_UNPAID)

    def test_bill_list_filters_by_status_and_highlights_unpaid(self):
        unpaid = self._bill(hour=8)
        paid = self._bill(hour=9)
        paid.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get("/bills/?status=unpaid")
        self.assertEqual(list(response.context["bills"]), [unpaid])
        self.assertContains(response, 'class="table-warning"')

    def test_patient_page_shows_unpaid_balance(self):
        self._bill(extra="20.00", hour=8)
        paid = self._bill(hour=9)
        paid.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertEqual(response.context["unpaid_totals"], [("RON", Decimal("120.00"))])
        self.assertContains(response, "Unpaid balance:")

    # --- report --------------------------------------------------------

    def test_report_matches_sum_of_paid_bills(self):
        day = timezone.make_aware(datetime(2026, 4, 7, 12, 0))
        other_day = day + timedelta(days=1)
        paid_specs = [
            (self.doc_a, "10.00", Bill.PAYMENT_CASH, day),
            (self.doc_a, "0.00", Bill.PAYMENT_CARD, day),
            (self.doc_b, "35.50", Bill.PAYMENT_CASH, day),
        ]
        expected = Decimal("0")
        for hour, (doctor, extra, method, when) in enumerate(paid_specs, start=8):
            bill = self._bill(doctor=doctor, extra=extra, hour=hour)
            bill.mark_paid(method, paid_at=when)
            expected += bill.total_cost
        # Excluded: unpaid, cancelled after payment, paid on another day.
        self._bill(hour=12)
        cancelled = self._bill(hour=13)
        cancelled.mark_paid(Bill.PAYMENT_CASH, paid_at=day)
        cancelled.cancel()
        self._bill(hour=14).mark_paid(Bill.PAYMENT_CASH, paid_at=other_day)

        response = self.client.get("/bills/report/?period=day&date=2026-04-07")
        ctx = response.context
        self.assertEqual(
            [(t["currency"], t["total"], t["count"]) for t in ctx["totals"]],
            [("RON", expected, 3)],
        )
        by_method = {r["payment_method"]: r["total"] for r in ctx["by_method"]}
        self.assertEqual(by_method, {"cash": Decimal("245.50"), "card": Decimal("100.00")})
        by_doctor = {r["doctor"].lastname: r["total"] for r in ctx["by_doctor"]}
        self.assertEqual(by_doctor, {"Alpha": Decimal("210.00"), "Beta": Decimal("135.50")})
        self.assertEqual(sum(by_method.values()), expected)
        self.assertEqual(sum(by_doctor.values()), expected)

    def test_monthly_report_covers_whole_month(self):
        early = timezone.make_aware(datetime(2026, 4, 1, 0, 30))
        late = timezone.make_aware(datetime(2026, 4, 30, 23, 30))
        self._bill(hour=8).mark_paid(Bill.PAYMENT_CASH, paid_at=early)
        self._bill(hour=9).mark_paid(Bill.PAYMENT_CASH, paid_at=late)
        self._bill(hour=10).mark_paid(
            Bill.PAYMENT_CASH, paid_at=late + timedelta(hours=1)
        )
        response = self.client.get("/bills/report/?period=month&date=2026-04-15")
        self.assertEqual(response.context["totals"][0]["count"], 2)

    def test_report_groups_admission_bills_by_admission_doctor(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doc_b,
            bed=self.bed,
            admission_date="2026-04-07T12:00Z",
        )
        bill = Bill.objects.create(
            patient=self.patient, admission=admission, consultation_code=self.code
        )
        when = timezone.make_aware(datetime(2026, 4, 7, 15, 0))
        bill.mark_paid(Bill.PAYMENT_INSURANCE, paid_at=when)
        response = self.client.get("/bills/report/?period=day&date=2026-04-07")
        self.assertEqual(
            [r["doctor"] for r in response.context["by_doctor"]], [self.doc_b]
        )

    def test_report_defaults_to_today(self):
        self._bill().mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get("/bills/report/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["totals"][0]["count"], 1)


    def test_admin_locks_paid_bills(self):
        admin_user = get_user_model().objects.create_superuser(
            "billadmin", "billadmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        url = f"/admin/registryform/bill/{bill.pk}/change/"
        response = self.client.get(url)
        self.assertNotContains(response, 'name="additional_cost"')
        self.assertContains(response, 'name="status"')
        response = self.client.post(url, {"status": "unpaid"})
        self.assertEqual(response.status_code, 200)  # re-rendered with error
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        response = self.client.get(f"/admin/registryform/bill/{bill.pk}/delete/")
        self.assertEqual(response.status_code, 403)

    # --- deletion protection ------------------------------------------

    def test_deleting_visit_with_paid_bill_is_refused(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        with self.assertRaises(ProtectedError):
            bill.visit.delete()
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())
        self.assertTrue(Bill.objects.filter(pk=bill.pk).exists())

    def test_deleting_visit_with_cancelled_bill_is_refused(self):
        bill = self._bill()
        bill.cancel()
        with self.assertRaises(ProtectedError):
            bill.visit.delete()

    def test_deleting_visit_with_only_unpaid_bills_cascades(self):
        bill = self._bill()
        bill.visit.delete()
        self.assertFalse(Bill.objects.filter(pk=bill.pk).exists())

    def test_deleting_patient_with_paid_bill_is_refused(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CARD)
        with self.assertRaises(ProtectedError):
            self.patient.delete()
        # Nothing was deleted: the whole cascade is rolled back.
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())
        self.assertTrue(Encounter.objects.filter(visit_id=bill.visit_id).exists())

    def test_deleting_admission_with_paid_bill_is_refused(self):
        admission = Admission.objects.create(
            patient=self.patient, bed=self.bed, admission_date="2026-04-07T12:00Z"
        )
        Bill.objects.create(
            patient=self.patient, admission=admission, consultation_code=self.code
        ).mark_paid(Bill.PAYMENT_INSURANCE)
        with self.assertRaises(ProtectedError):
            admission.delete()

    def test_paid_bill_cannot_be_deleted_directly(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        with self.assertRaises(ProtectedError):
            bill.delete()

    def test_visit_delete_view_explains_and_refuses(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        url = f"/visit/delete/{bill.visit_id}/"
        response = self.client.get(url)
        self.assertContains(response, bill.invoice_label)
        self.assertContains(response, "cannot be deleted")
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Cannot delete this record")
        self.assertNotContains(response, "Visit deleted successfully.")
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())

    def test_patient_delete_view_refuses_with_paid_bill(self):
        self._bill().mark_paid(Bill.PAYMENT_CASH)
        response = self.client.post(f"/patient/delete/{self.patient.pk}/", follow=True)
        self.assertContains(response, "Cannot delete this record")
        self.assertTrue(Patient.objects.filter(pk=self.patient.pk).exists())

    def test_visit_delete_view_still_works_with_unpaid_bill(self):
        bill = self._bill()
        response = self.client.post(f"/visit/delete/{bill.visit_id}/", follow=True)
        self.assertContains(response, "Visit deleted successfully.")
        self.assertFalse(Bill.objects.filter(pk=bill.pk).exists())

    def test_admin_shows_paid_bills_as_protected_on_visit_delete(self):
        admin_user = get_user_model().objects.create_superuser(
            "visitadmin", "visitadmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        url = f"/admin/registryform/visit/{bill.visit_id}/delete/"
        response = self.client.get(url)
        self.assertContains(response, "Cannot delete visit")
        self.client.post(url, {"post": "yes"})
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())

    def test_admin_bulk_delete_refuses_selection_with_paid_bills(self):
        admin_user = get_user_model().objects.create_superuser(
            "bulkadmin", "bulkadmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        unpaid = self._bill(hour=8)
        paid = self._bill(hour=9)
        paid.mark_paid(Bill.PAYMENT_CASH)
        self.client.post(
            "/admin/registryform/bill/",
            {
                "action": "delete_selected",
                "_selected_action": [unpaid.pk, paid.pk],
                "post": "yes",
            },
        )
        # The whole action is refused; nothing is deleted.
        self.assertTrue(Bill.objects.filter(pk=unpaid.pk).exists())
        self.assertTrue(Bill.objects.filter(pk=paid.pk).exists())


class MeasurementNotesEncryptionTests(TestCase):
    """ClinicalMeasurement.notes is PHI and must be stored encrypted (#50)."""

    def _raw_notes(self, table, pk_col, pk):
        with connection.cursor() as cursor:
            cursor.execute(f"SELECT notes FROM {table} WHERE {pk_col} = %s", [pk])
            return cursor.fetchone()[0]

    def test_notes_stored_as_ciphertext(self):
        patient = Patient.objects.create(firstname="Enc", lastname="Rypt")
        m = ClinicalMeasurement.objects.create(
            patient=patient, measured_at=date(2026, 4, 1), notes="Palpitations at night"
        )
        raw = self._raw_notes("registryform_clinicalmeasurement", "id", m.pk)
        self.assertNotIn("Palpitations", raw)
        m.refresh_from_db()
        self.assertEqual(m.notes, "Palpitations at night")

    def test_history_notes_stored_as_ciphertext(self):
        patient = Patient.objects.create(firstname="Enc", lastname="Hist")
        m = ClinicalMeasurement.objects.create(
            patient=patient, measured_at=date(2026, 4, 1), notes="Syncope episode"
        )
        h = m.history.get()
        raw = self._raw_notes(
            "registryform_historicalclinicalmeasurement", "history_id", h.history_id
        )
        self.assertNotIn("Syncope", raw)
        self.assertEqual(h.notes, "Syncope episode")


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
                " VALUES ('Old', 'Row', %s)",
                [timezone.now()],
            )
            patient_id = cursor.lastrowid
            # Simulate rows written before the field was encrypted.
            cursor.execute(
                "INSERT INTO registryform_clinicalmeasurement"
                " (patient_id, measured_at, sequence, notes) VALUES (%s, %s, 1, %s)",
                [patient_id, "2026-01-01", "Legacy plaintext note"],
            )
            self.measurement_id = cursor.lastrowid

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


class AttributionTests(TestCase):
    """created_by, Doctor.user and history_user attribution (#69)."""

    def setUp(self):
        User = get_user_model()
        # A receptionist: an account with no Doctor record.
        self.receptionist = User.objects.create_user(
            username="reception",
            email="reception@example.com",
            password="pass1234",
            first_name="Rita",
            last_name="Desk",
        )
        self.doctor_user = User.objects.create_user(
            username="drhart", email="drhart@example.com", password="pass1234"
        )
        self.doctor = Doctor.objects.create(
            firstname="Nina", lastname="Hart", user=self.doctor_user
        )
        self.patient = Patient.objects.create(firstname="Ada", lastname="Byte")
        self.room = Room.objects.create(name="Exam Attr", room_type="examination")
        self.ward = Room.objects.create(name="Ward Attr", room_type="ward")
        self.bed = Bed.objects.create(label="WA-1", room=self.ward)
        self.code = ConsultationCode.objects.create(
            code="ATTR-1", description="Consult", fixed_cost="50.00"
        )
        self.client.login(username="reception", password="pass1234")

    def _create_visit(self):
        self.client.post(
            "/visit/new/",
            {
                "patientnumber": self.patient.pk,
                "visitdatetime": "2026-03-20T10:30",
                "duration": 30,
                "details": "Follow-up",
                "doctor": self.doctor.pk,
                "room": self.room.pk,
            },
        )
        return Visit.objects.get()

    def test_doctor_user_link_is_optional(self):
        doctor = Doctor.objects.create(firstname="No", lastname="Login")
        self.assertIsNone(doctor.user)
        self.assertEqual(self.doctor_user.doctor_profile, self.doctor)
        self.assertFalse(hasattr(self.receptionist, "doctor_profile"))

    def test_visit_created_by_receptionist_not_doctor(self):
        visit = self._create_visit()
        self.assertEqual(visit.created_by, self.receptionist)
        self.assertEqual(visit.doctor, self.doctor)

    def test_admission_created_by(self):
        self.client.post(
            "/admission/new/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-04-05T10:00",
                "reason": "Monitoring",
            },
        )
        self.assertEqual(Admission.objects.get().created_by, self.receptionist)

    def test_measurement_created_by(self):
        self.client.login(username="drhart", password="pass1234")
        self.client.post(
            "/measurement/new/",
            {"patient": self.patient.pk, "measured_at": "2026-02-01", "heart_rate": 70},
        )
        self.assertEqual(ClinicalMeasurement.objects.get().created_by, self.doctor_user)

    def test_bill_created_by(self):
        visit = self._create_visit()
        self.client.post(
            "/bill/new/",
            {
                "patient": self.patient.pk,
                "visit": visit.pk,
                "consultation_code": self.code.pk,
                "additional_cost": "0",
            },
        )
        self.assertEqual(Bill.objects.get().created_by, self.receptionist)

    def test_editing_keeps_original_creator(self):
        visit = self._create_visit()
        self.client.login(username="drhart", password="pass1234")
        self.client.post(
            f"/visit/edit/{visit.pk}/",
            {
                "patientnumber": self.patient.pk,
                "visitdatetime": "2026-03-20T11:00",
                "duration": 30,
                "details": "Moved",
                "doctor": self.doctor.pk,
                "room": self.room.pk,
            },
        )
        visit.refresh_from_db()
        self.assertEqual(visit.details, "Moved")
        self.assertEqual(visit.created_by, self.receptionist)

    def test_history_records_acting_user(self):
        visit = self._create_visit()
        self.client.login(username="drhart", password="pass1234")
        self.client.post(f"/visit/delete/{visit.pk}/")
        users = list(
            Visit.history.filter(id=visit.pk)
            .order_by("history_id")
            .values_list("history_type", "history_user__username")
        )
        self.assertEqual(users[0], ("+", "reception"))
        self.assertEqual(users[-1], ("-", "drhart"))

    def test_edit_page_shows_creator(self):
        visit = self._create_visit()
        response = self.client.get(f"/visit/edit/{visit.pk}/")
        self.assertContains(response, "Created by")
        self.assertContains(response, "Rita Desk")

    def test_created_by_not_settable_through_form(self):
        self.client.post(
            "/visit/new/",
            {
                "patientnumber": self.patient.pk,
                "visitdatetime": "2026-03-21T10:30",
                "duration": 30,
                "details": "x",
                "doctor": self.doctor.pk,
                "room": self.room.pk,
                "created_by": self.doctor_user.pk,
            },
        )
        self.assertEqual(Visit.objects.get().created_by, self.receptionist)

    def test_admin_create_stamps_created_by(self):
        admin_user = get_user_model().objects.create_superuser(
            "attradmin", "attradmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        response = self.client.post(
            "/admin/registryform/clinicalmeasurement/add/",
            {"patient": self.patient.pk, "measured_at": "2026-02-02", "sequence": 1},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ClinicalMeasurement.objects.get().created_by, admin_user)


class VisitStatusTests(TestCase):
    """Visit status workflow and daily reception list (#66)."""

    def setUp(self):
        User = get_user_model()
        self.receptionist = User.objects.create_user(
            username="desk66", email="desk66@example.com", password="pass1234"
        )
        self.doctor_user = User.objects.create_user(
            username="doc66", email="doc66@example.com", password="pass1234"
        )
        self.doctor = Doctor.objects.create(
            firstname="Dora", lastname="Pulse", user=self.doctor_user
        )
        self.other_doctor = Doctor.objects.create(firstname="Otto", lastname="Beat")
        self.patient = Patient.objects.create(firstname="Pia", lastname="Tient")
        self.other_patient = Patient.objects.create(firstname="Ola", lastname="Next")
        self.room = Room.objects.create(name="Exam 66", room_type="examination")
        self.room2 = Room.objects.create(name="Exam 67", room_type="examination")
        self.ward = Room.objects.create(name="Ward 66", room_type="ward")
        self.bed = Bed.objects.create(label="W66-1", room=self.ward)
        self.now = timezone.localtime().replace(second=0, microsecond=0)
        self.slot = self.now.replace(hour=10, minute=0)
        self.client.login(username="desk66", password="pass1234")

    def _visit(self, when=None, patient=None, doctor=None, room=None, **kwargs):
        return Visit.objects.create(
            patientnumber=patient or self.patient,
            doctor=doctor or self.doctor,
            room=room or self.room,
            visitdatetime=when or self.slot,
            duration=30,
            **kwargs,
        )

    def _clashing_visit(self):
        """Same room, doctor slot; different patient."""
        return Visit(
            patientnumber=self.other_patient,
            doctor=self.doctor,
            room=self.room,
            visitdatetime=self.slot,
            duration=30,
            details="x",
        )

    # --- model ---------------------------------------------------------

    def test_new_visit_is_scheduled(self):
        self.assertEqual(self._visit().status, Visit.STATUS_SCHEDULED)

    def test_happy_path(self):
        visit = self._visit()
        for status in ("checked_in", "in_progress", "completed"):
            visit.set_status(status)
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_COMPLETED)

    def test_invalid_transition_rejected(self):
        visit = self._visit()
        with self.assertRaises(ValidationError):
            visit.set_status(Visit.STATUS_COMPLETED)
        with self.assertRaises(ValidationError):
            visit.set_status("bogus")
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_SCHEDULED)

    def test_status_changes_recorded_in_history(self):
        visit = self._visit()
        visit.set_status(Visit.STATUS_CHECKED_IN)
        visit.set_status(Visit.STATUS_CANCELLED)
        statuses = list(
            visit.history.order_by("history_id").values_list("status", flat=True)
        )
        self.assertEqual(statuses, ["scheduled", "checked_in", "cancelled"])

    def test_active_visit_blocks_slot(self):
        self._visit()
        with self.assertRaises(ValidationError) as ctx:
            self._clashing_visit().full_clean()
        self.assertIn("room", ctx.exception.message_dict)
        self.assertIn("doctor", ctx.exception.message_dict)

    def test_cancelled_visit_does_not_block_new_booking(self):
        self._visit().set_status(Visit.STATUS_CANCELLED)
        clash = self._clashing_visit()
        clash.full_clean()  # no ValidationError
        clash.save()
        self.assertEqual(Encounter.objects.count(), 2)

    def test_no_show_visit_does_not_block_new_booking(self):
        self._visit().set_status(Visit.STATUS_NO_SHOW)
        self._clashing_visit().full_clean()

    def test_cancelled_visit_does_not_block_same_patient(self):
        self._visit().set_status(Visit.STATUS_CANCELLED)
        Visit(
            patientnumber=self.patient,
            doctor=self.other_doctor,
            room=self.room2,
            visitdatetime=self.slot,
            duration=30,
            details="x",
        ).full_clean()

    def test_cancelled_visit_does_not_block_admission_for_doctor(self):
        self._visit().set_status(Visit.STATUS_CANCELLED)
        Admission(
            patient=self.other_patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=self.slot,
            reason="x",
        ).full_clean()

    def test_admissions_still_block(self):
        Admission.objects.create(
            patient=self.other_patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=self.slot,
        )
        with self.assertRaises(ValidationError):
            self._visit_unsaved_for_doctor().full_clean()

    def _visit_unsaved_for_doctor(self):
        return Visit(
            patientnumber=self.patient,
            doctor=self.doctor,
            room=self.room,
            visitdatetime=self.slot,
            duration=30,
            details="x",
        )

    def test_cancelled_visit_stays_in_records_and_calendar(self):
        visit = self._visit()
        visit.set_status(Visit.STATUS_CANCELLED)
        self.assertTrue(Encounter.objects.filter(visit=visit).exists())
        response = self.client.get("/schedule/events/")
        event = response.json()[0]
        self.assertEqual(event["extendedProps"]["status"], "cancelled")
        self.assertIn("encounter-inactive", event["classNames"])
        self.assertEqual(event["color"], Visit.STATUS_STYLES["cancelled"][1])

    def test_reinstate_when_slot_free(self):
        visit = self._visit()
        visit.set_status(Visit.STATUS_NO_SHOW)
        visit.set_status(Visit.STATUS_SCHEDULED)
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_SCHEDULED)

    def test_reinstate_refused_when_slot_taken(self):
        visit = self._visit()
        visit.set_status(Visit.STATUS_CANCELLED)
        self._clashing_visit().save()
        with self.assertRaises(ValidationError):
            visit.set_status(Visit.STATUS_SCHEDULED)
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_CANCELLED)

    def test_editing_cancelled_visit_skips_conflict_check(self):
        visit = self._visit()
        visit.set_status(Visit.STATUS_CANCELLED)
        self._clashing_visit().save()
        visit.details = "Patient called to cancel"
        visit.full_clean()  # its old slot is taken, but it no longer needs it

    def test_status_actions_match_transitions(self):
        for status in dict(Visit.STATUS_CHOICES):
            visit = Visit(status=status)
            self.assertEqual(
                [t for t, _label, _style in visit.status_actions],
                list(Visit.TRANSITIONS[status]),
            )

    # --- views ---------------------------------------------------------

    def test_status_view_changes_status_and_redirects_to_next(self):
        visit = self._visit()
        response = self.client.post(
            f"/visit/{visit.pk}/status/",
            {"status": "checked_in", "next": "/visits/today/?doctor=all"},
        )
        self.assertRedirects(response, "/visits/today/?doctor=all", fetch_redirect_response=False)
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_CHECKED_IN)
        last = visit.history.order_by("-history_id").first()
        self.assertEqual(last.history_user, self.receptionist)

    def test_status_view_rejects_bad_transition_with_message(self):
        visit = self._visit()
        response = self.client.post(
            f"/visit/{visit.pk}/status/", {"status": "completed"}, follow=True
        )
        self.assertContains(response, "cannot go from")
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_SCHEDULED)

    def test_status_view_ignores_external_next(self):
        visit = self._visit()
        response = self.client.post(
            f"/visit/{visit.pk}/status/",
            {"status": "checked_in", "next": "https://evil.example.com/"},
        )
        self.assertEqual(response["Location"], "/visits/today/")

    def test_status_view_is_post_only_and_requires_login(self):
        visit = self._visit()
        self.assertEqual(self.client.get(f"/visit/{visit.pk}/status/").status_code, 405)
        self.client.logout()
        response = self.client.post(f"/visit/{visit.pk}/status/", {"status": "cancelled"})
        self.assertIn("/accounts/login/", response["Location"])
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_SCHEDULED)

    def test_status_change_is_audited(self):
        visit = self._visit()
        self.client.post(f"/visit/{visit.pk}/status/", {"status": "checked_in"})
        self.client.get("/visits/today/")
        paths = set(AuditLog.objects.values_list("path", flat=True))
        self.assertIn(f"/visit/{visit.pk}/status/", paths)
        self.assertIn("/visits/today/", paths)

    def test_today_lists_only_todays_visits_in_time_order(self):
        late = self._visit(when=self.slot.replace(hour=15))
        early = self._visit(when=self.slot.replace(hour=9), patient=self.other_patient)
        self._visit(when=self.slot + timedelta(days=1))
        response = self.client.get("/visits/today/")
        self.assertEqual(list(response.context["visits"]), [early, late])

    def test_today_defaults_to_all_doctors_for_receptionist(self):
        mine = self._visit()
        other = self._visit(
            when=self.slot.replace(hour=11), doctor=self.other_doctor, room=self.room2,
            patient=self.other_patient,
        )
        response = self.client.get("/visits/today/")
        self.assertEqual(response.context["selected_doctor"], "all")
        self.assertEqual(set(response.context["visits"]), {mine, other})

    def test_today_defaults_to_own_visits_for_doctor(self):
        mine = self._visit()
        self._visit(
            when=self.slot.replace(hour=11), doctor=self.other_doctor, room=self.room2,
            patient=self.other_patient,
        )
        self.client.login(username="doc66", password="pass1234")
        response = self.client.get("/visits/today/")
        self.assertEqual(list(response.context["visits"]), [mine])
        self.assertContains(response, "(me)")
        # ...and can still see everyone.
        response = self.client.get("/visits/today/?doctor=all")
        self.assertEqual(len(response.context["visits"]), 2)

    def test_today_filters_by_room_and_date(self):
        self._visit()
        in_room2 = self._visit(
            when=self.slot.replace(hour=11), room=self.room2, patient=self.other_patient
        )
        response = self.client.get(f"/visits/today/?doctor=all&room={self.room2.pk}")
        self.assertEqual(list(response.context["visits"]), [in_room2])
        tomorrow = self._visit(when=self.slot + timedelta(days=1))
        day = (self.slot + timedelta(days=1)).date().isoformat()
        response = self.client.get(f"/visits/today/?date={day}&doctor=all")
        self.assertEqual(list(response.context["visits"]), [tomorrow])
        self.assertFalse(response.context["is_today"])

    def test_today_query_count_is_constant(self):
        self._visit()
        with CaptureQueriesContext(connection) as small:
            self.client.get("/visits/today/?doctor=all")
        for hour in range(11, 17):
            self._visit(
                when=self.slot.replace(hour=hour),
                patient=Patient.objects.create(firstname=f"P{hour}", lastname="Q"),
            )
        with CaptureQueriesContext(connection) as large:
            self.client.get("/visits/today/?doctor=all")
        self.assertEqual(len(small), len(large))

    def test_today_shows_status_buttons(self):
        visit = self._visit()
        response = self.client.get("/visits/today/")
        self.assertContains(response, f'action="/visit/{visit.pk}/status/"')
        self.assertContains(response, "Check in")
        self.assertContains(response, "Cancel visit")

    def test_visit_list_filters_by_status(self):
        keep = self._visit()
        gone = self._visit(when=self.slot.replace(hour=11), patient=self.other_patient)
        gone.set_status(Visit.STATUS_CANCELLED)
        response = self.client.get("/visits/?status=scheduled")
        self.assertEqual(list(response.context["visits"]), [keep])

    def test_edit_page_shows_status_actions_outside_form(self):
        visit = self._visit()
        response = self.client.get(f"/visit/edit/{visit.pk}/")
        html = response.content.decode()
        self.assertIn(f'action="/visit/{visit.pk}/status/"', html)
        # The status forms come before the edit form (forms can't be nested).
        self.assertLess(html.index("/status/"), html.index('<form method="post">'))


class DeskDashboardTests(TestCase):
    """The Desk dashboard (#46)."""

    def setUp(self):
        User = get_user_model()
        self.receptionist = User.objects.create_user(
            username="desk46", email="desk46@example.com", password="pass1234",
            first_name="Rita", last_name="Front",
        )
        self.doctor_user = User.objects.create_user(
            username="doc46", email="doc46@example.com", password="pass1234"
        )
        self.doctor = Doctor.objects.create(firstname="Dora", lastname="Desk", user=self.doctor_user)
        self.other_doctor = Doctor.objects.create(firstname="Otto", lastname="Other")
        self.room = Room.objects.create(name="Exam 46", room_type="examination")
        self.room2 = Room.objects.create(name="Exam 47", room_type="examination")
        self.ward = Room.objects.create(name="Ward 46", room_type="ward")
        self.beds = [Bed.objects.create(label=f"W46-{i}", room=self.ward) for i in range(3)]
        self.code = ConsultationCode.objects.create(code="D46", description="x", fixed_cost="100.00")
        self.slot = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
        self.client.login(username="desk46", password="pass1234")

    def _patient(self, name="Pat"):
        return Patient.objects.create(firstname=name, lastname="Desk")

    def _visit(self, hour=9, doctor=None, room=None, status=None):
        visit = Visit.objects.create(
            patientnumber=self._patient(f"V{hour}"),
            doctor=doctor or self.doctor,
            room=room or self.room,
            visitdatetime=self.slot.replace(hour=hour),
            duration=30,
            details="x",
        )
        for step in {
            "checked_in": ["checked_in"],
            "completed": ["checked_in", "in_progress", "completed"],
            "cancelled": ["cancelled"],
        }.get(status, []):
            visit.set_status(step)
        return visit

    def _admit(self, bed, hours_ago=2, hours=24):
        return Admission.objects.create(
            patient=self._patient(f"A{bed.pk}"),
            doctor=self.doctor,
            bed=bed,
            admission_date=timezone.now() - timedelta(hours=hours_ago),
            duration=hours,
            reason="x",
        )

    def _populate(self, n):
        for i in range(n):
            self._visit(hour=8 + i, room=self.room if i % 2 else self.room2)
        for bed in self.beds[: min(n, len(self.beds))]:
            if not bed.admission_set.exists():
                self._admit(bed)
        for visit in Visit.objects.all()[:n]:
            Bill.objects.create(patient=visit.patientnumber, visit=visit, consultation_code=self.code)

    def test_logged_out_users_are_redirected(self):
        self.client.logout()
        response = self.client.get("/desk/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_logged_out_users_see_no_data(self):
        self._visit()
        self.client.logout()
        response = self.client.get("/desk/", follow=True)
        self.assertNotContains(response, "V9 Desk")

    def test_visit_counts_ignore_cancelled(self):
        self._visit(hour=9, status="completed")
        self._visit(hour=10, status="checked_in", room=self.room2)
        self._visit(hour=11, status="cancelled")
        self._visit(hour=12)
        ctx = self.client.get("/desk/").context
        self.assertEqual(ctx["visits_today_total"], 3)
        self.assertEqual(ctx["visits_today_done"], 1)
        self.assertEqual(ctx["visits_today_waiting"], 1)
        # The list shows what's still ahead: not completed, not cancelled.
        self.assertEqual([v.patientnumber.firstname for v in ctx["today_visits"]], ["V10", "V12"])

    def test_receptionist_sees_all_doctors_doctor_sees_own(self):
        self._visit(hour=9)
        self._visit(hour=10, doctor=self.other_doctor, room=self.room2)
        response = self.client.get("/desk/")
        self.assertEqual(len(response.context["today_visits"]), 2)
        self.assertContains(response, "Next appointments today")
        self.client.login(username="doc46", password="pass1234")
        response = self.client.get("/desk/")
        self.assertEqual([v.doctor for v in response.context["today_visits"]], [self.doctor])
        self.assertContains(response, "Your next appointments")
        # Summary numbers stay clinic-wide.
        self.assertEqual(response.context["visits_today_total"], 2)

    def test_admissions_and_free_beds(self):
        self._admit(self.beds[0])
        self._admit(self.beds[1], hours_ago=48, hours=24)  # already discharged
        ctx = self.client.get("/desk/").context
        self.assertEqual(ctx["current_admissions_count"], 1)
        self.assertEqual(ctx["free_beds"], 2)
        self.assertEqual(ctx["total_beds"], 3)
        self.assertEqual(ctx["wards"], [{"name": "Ward 46", "free": 2, "total": 3}])

    def test_new_patient_counts(self):
        old = self._patient("Old")
        Patient.objects.filter(pk=old.pk).update(registration_date=timezone.now() - timedelta(days=400))
        self._patient("New")
        ctx = self.client.get("/desk/").context
        self.assertEqual(ctx["patients_week"], 1)
        self.assertEqual(ctx["patients_month"], 1)
        self.assertEqual(ctx["patients_total"], 2)

    def test_unpaid_totals_exclude_paid_and_cancelled(self):
        visits = [self._visit(hour=h, room=self.room if h % 2 else self.room2) for h in (9, 10, 11)]
        bills = [
            Bill.objects.create(patient=v.patientnumber, visit=v, consultation_code=self.code, additional_cost="5.00")
            for v in visits
        ]
        bills[1].mark_paid(Bill.PAYMENT_CASH)
        bills[2].cancel()
        ctx = self.client.get("/desk/").context
        self.assertEqual(ctx["unpaid_count"], 1)
        self.assertEqual(ctx["unpaid_totals"][0]["currency"], "RON")
        self.assertEqual(ctx["unpaid_totals"][0]["total"], Decimal("105.00"))
        self.assertEqual(ctx["oldest_unpaid"], [bills[0]])

    def test_recent_activity_shows_who_and_collapses_repeats(self):
        visit = self._visit()
        self.client.post(f"/visit/{visit.pk}/status/", {"status": "checked_in"})
        self.client.post(f"/visit/{visit.pk}/status/", {"status": "in_progress"})
        response = self.client.get("/desk/")
        changes = [
            item for item in response.context["recent_activity"]
            if item["label"] == "Visit" and item["type"] == "~"
        ]
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["user"], self.receptionist)
        self.assertContains(response, "Rita Front")

    def test_recent_activity_handles_deleted_records(self):
        visit = self._visit()
        visit_id = visit.pk
        visit.delete()
        items = self.client.get("/desk/").context["recent_activity"]
        deleted = [i for i in items if i["type"] == "-" and i["object_id"] == visit_id]
        self.assertEqual(len(deleted), 1)
        self.assertEqual(deleted[0]["url"], "")

    def test_no_encrypted_fields_rendered(self):
        patient = Patient.objects.create(
            firstname="Enc", lastname="Check", medicalhistory="SECRET-HISTORY"
        )
        Visit.objects.create(
            patientnumber=patient, doctor=self.doctor, room=self.room,
            visitdatetime=self.slot, duration=30, details="SECRET-DETAILS",
        )
        response = self.client.get("/desk/")
        self.assertNotContains(response, "SECRET-HISTORY")
        self.assertNotContains(response, "SECRET-DETAILS")

    def test_desk_access_is_audited(self):
        self.client.get("/desk/")
        self.assertTrue(AuditLog.objects.filter(path="/desk/").exists())

    def test_query_count_is_constant(self):
        self._populate(1)
        with CaptureQueriesContext(connection) as small:
            self.client.get("/desk/")
        self._populate(6)
        with CaptureQueriesContext(connection) as large:
            self.client.get("/desk/")
        self.assertEqual(len(small), len(large))

    def test_empty_dashboard_renders(self):
        Bed.objects.all().delete()
        response = self.client.get("/desk/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No more appointments today.")
        self.assertContains(response, "No unpaid bills.")


class AuditLoggingCoverageTests(TestCase):
    """Every registry view is audited unless it is explicitly exempt (#51)."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="auditor", email="auditor@example.com", password="pw"
        )
        self.client.force_login(self.user)

    def _registry_urls(self):
        from django.urls import reverse

        from . import urls as registry_urls

        for pattern in registry_urls.urlpatterns:
            kwargs = {name: 999999 for name in pattern.pattern.converters}
            yield pattern.name, reverse(pattern.name, kwargs=kwargs)

    def test_every_registry_url_is_audited_except_exempt(self):
        from .middleware import AUDIT_EXEMPT_URL_NAMES

        for name, url in self._registry_urls():
            with self.subTest(url=url):
                AuditLog.objects.all().delete()
                self.client.get(url)
                logged = AuditLog.objects.filter(path=url, user=self.user).exists()
                self.assertEqual(logged, name not in AUDIT_EXEMPT_URL_NAMES)

    def test_paths_missed_by_old_keyword_list_are_audited(self):
        for url in (
            "/schedule/",
            "/schedule/events/",
            "/medication-entry/new/",
            "/medication-entry/edit/999999/",
            "/medication-entry/delete/999999/",
        ):
            with self.subTest(url=url):
                self.client.get(url)
                self.assertTrue(AuditLog.objects.filter(path=url).exists())

    def test_post_is_audited_with_method(self):
        self.client.post("/medication-entry/delete/999999/")
        self.assertTrue(
            AuditLog.objects.filter(
                path="/medication-entry/delete/999999/", action="POST"
            ).exists()
        )

    def test_exempt_list_is_only_public_pages(self):
        from .middleware import AUDIT_EXEMPT_URL_NAMES

        self.assertEqual(AUDIT_EXEMPT_URL_NAMES, {"home", "about"})

    def test_anonymous_requests_are_not_logged(self):
        self.client.logout()
        self.client.get("/patients/")
        self.assertFalse(AuditLog.objects.exists())

    def test_non_registry_pages_are_not_logged(self):
        self.client.get("/accounts/login/")
        self.assertFalse(AuditLog.objects.exists())

    def test_admin_pages_for_registry_models_are_audited(self):
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save()
        self.client.get("/admin/registryform/medicationentry/")
        self.client.get("/admin/registryform/patient/")
        self.client.get("/admin/")
        paths = set(AuditLog.objects.values_list("path", flat=True))
        self.assertIn("/admin/registryform/medicationentry/", paths)
        self.assertIn("/admin/registryform/patient/", paths)
        self.assertNotIn("/admin/", paths)


class SiteMenuTests(TestCase):
    """Site menu (#58): links per login state and active-page highlighting."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="menuuser", email="menu@example.com", password="pw"
        )

    def test_anonymous_menu_has_no_registry_links(self):
        response = self.client.get("/")
        self.assertContains(response, 'data-cd-menu-trigger')
        self.assertContains(response, 'href="/about/"')
        self.assertNotContains(response, 'href="/patients/"')
        self.assertNotContains(response, 'href="/visit/new/"')
        self.assertContains(response, 'href="/accounts/login/"')

    def test_signed_in_menu_lists_sections_and_quick_actions(self):
        self.client.force_login(self.user)
        response = self.client.get("/desk/")
        for url in (
            "/visits/today/", "/schedule/", "/patients/", "/visits/", "/admissions/",
            "/bills/", "/bills/report/", "/patient/new/", "/visit/new/",
            "/admission/new/", "/bill/new/", "/measurement/new/",
        ):
            with self.subTest(url=url):
                self.assertContains(response, f'href="{url}"')
        self.assertContains(response, "Signed in as")

    def test_current_page_is_marked(self):
        self.client.force_login(self.user)
        response = self.client.get("/desk/")
        self.assertRegex(
            response.content.decode(),
            r'class="cd-menu-item active" href="/desk/" aria-current="page"',
        )

    def test_section_is_marked_for_pages_inside_it(self):
        self.client.force_login(self.user)
        response = self.client.get("/bills/")
        self.assertEqual(response.context["nav"], {"url_name": "bill_list", "section": "registry"})
        self.assertRegex(
            response.content.decode(),
            r'class="cd-menu-item active"[^>]*aria-controls="cd-sub-registry"',
        )

    def test_language_switch_returns_to_the_same_page(self):
        self.client.force_login(self.user)
        response = self.client.get("/bills/?status=unpaid")
        self.assertContains(response, 'name="next" value="/bills/?status=unpaid"')


class RowActionMenuTests(TestCase):
    """Row actions live in a "⋯" menu per table row."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="rowmenu", email="rowmenu@example.com", password="pw"
        )
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(firstname="Ana", lastname="Radu")
        self.room = Room.objects.create(name="Cab 1", room_type="examination")
        now = timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0)
        self.visit = Visit.objects.create(
            patientnumber=self.patient, room=self.room, visitdatetime=now, duration=30
        )

    def test_patient_list_menu_links(self):
        response = self.client.get("/patients/")
        self.assertContains(response, 'aria-label="Actions for Ana Radu"')
        for url in (
            f"/patient/edit/{self.patient.pk}/",
            f"/visit/new/?patient={self.patient.pk}",
            f"/admission/new/?patient={self.patient.pk}",
            f"/patient/{self.patient.pk}/measurements/",
            f"/patient/{self.patient.pk}/medication-plan/",
            f"/bills/?patient={self.patient.pk}",
        ):
            with self.subTest(url=url):
                self.assertContains(response, f'href="{url}"')

    def test_visit_list_menu_offers_billing(self):
        response = self.client.get("/visits/")
        self.assertContains(response, f'href="/bill/new/?visit={self.visit.pk}"')
        self.assertContains(response, f'href="/bills/?visit={self.visit.pk}"')

    def test_admission_list_has_no_delete(self):
        ward = Room.objects.create(name="Ward A", room_type="ward")
        bed = Bed.objects.create(label="A1", room=ward)
        admission = Admission.objects.create(
            patient=self.patient, bed=bed, admission_date=timezone.now() + timedelta(days=2)
        )
        response = self.client.get("/admissions/")
        self.assertContains(response, f'href="/bill/new/?admission={admission.pk}"')
        self.assertNotContains(response, "/admission/delete/")

    def test_today_keeps_next_step_as_button_and_rest_in_menu(self):
        response = self.client.get("/visits/today/")
        html = response.content.decode()
        button, menu = html.split('class="dropdown cd-row-menu"', 1)
        self.assertIn(">Check in</button>", button)
        self.assertIn("Cancel visit", menu)
        self.assertIn("No-show", menu)
        self.assertLess(menu.index("No-show"), menu.index("Cancel visit"))

    def test_cancelled_bill_has_no_menu(self):
        code = ConsultationCode.objects.create(code="C1", description="Consult", fixed_cost=Decimal("100"))
        bill = Bill.objects.create(patient=self.patient, visit=self.visit, consultation_code=code)
        bill.cancel()
        response = self.client.get("/bills/")
        self.assertNotContains(response, f"Actions for {bill.invoice_label}")


class VisitStatusActionSplitTests(TestCase):
    """Visit.primary_status_action / other_status_actions (Today page)."""

    def _visit(self, status):
        return Visit(status=status)

    def test_forward_step_is_primary(self):
        for status, target in (
            (Visit.STATUS_SCHEDULED, Visit.STATUS_CHECKED_IN),
            (Visit.STATUS_CHECKED_IN, Visit.STATUS_IN_PROGRESS),
            (Visit.STATUS_IN_PROGRESS, Visit.STATUS_COMPLETED),
        ):
            with self.subTest(status=status):
                self.assertEqual(self._visit(status).primary_status_action[0], target)

    def test_no_primary_for_undo_only_states(self):
        for status in (Visit.STATUS_COMPLETED, Visit.STATUS_CANCELLED, Visit.STATUS_NO_SHOW):
            with self.subTest(status=status):
                visit = self._visit(status)
                self.assertIsNone(visit.primary_status_action)
                self.assertEqual(len(visit.other_status_actions), len(visit.status_actions))

    def test_other_actions_put_destructive_last(self):
        others = self._visit(Visit.STATUS_SCHEDULED).other_status_actions
        self.assertEqual([a[0] for a in others], [Visit.STATUS_NO_SHOW, Visit.STATUS_CANCELLED])


class MalformedQueryParamTests(TestCase):
    """Malformed IDs and dates in the query string are ignored, never a 500 (#93)."""

    BAD_VALUES = ["abc", "1x", "-1", "0", "1.5", "²", "9" * 30]
    ID_PARAMS = ["patient", "visit", "admission", "plan", "doctor", "room", "bed", "duration"]

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="staff", password="pw")
        self.client.force_login(self.user)

    def test_issue_urls_ignore_bad_values(self):
        for url in (
            "/bills/?patient=abc",
            "/bills/?visit=1x",
            "/bills/?admission=1x",
            "/bill/new/?patient=abc",
            "/bill/new/?visit=abc",
            "/bill/new/?admission=abc",
            "/measurement/new/?patient=abc",
            "/medication-entry/new/?plan=abc",
            "/visits/today/?date=2026-02-30",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_every_registry_url_survives_bad_query_values(self):
        from django.urls import reverse

        from . import urls as registry_urls

        for pattern in registry_urls.urlpatterns:
            kwargs = {name: 999999 for name in pattern.pattern.converters}
            url = reverse(pattern.name, kwargs=kwargs)
            for value in self.BAD_VALUES:
                query = {name: value for name in self.ID_PARAMS}
                query["date"] = "2026-02-30"
                with self.subTest(url=url, value=value):
                    response = self.client.get(url, query)
                    self.assertLess(response.status_code, 500)

    def test_parse_positive_int(self):
        from .views import _parse_positive_int

        self.assertEqual(_parse_positive_int("42"), 42)
        self.assertEqual(_parse_positive_int(" 7 "), 7)
        self.assertEqual(_parse_positive_int(str(2**63 - 1)), 2**63 - 1)
        for value in [None, "", *self.BAD_VALUES, str(2**63)]:
            with self.subTest(value=value):
                self.assertIsNone(_parse_positive_int(value))

    def test_valid_patient_filter_still_applies(self):
        patient = Patient.objects.create(firstname="Ana", lastname="Pop")
        response = self.client.get("/measurement/new/", {"patient": patient.pk})
        self.assertEqual(response.context["patient"], patient)
