
from django.contrib.auth import get_user_model
from django.test import TestCase

from ..models import (
    Admission,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Doctor,
    Patient,
    Room,
    Visit,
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
