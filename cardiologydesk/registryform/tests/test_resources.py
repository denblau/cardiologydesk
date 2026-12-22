from datetime import datetime

from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import TestCase
from django.utils.translation import override

from ..models import (
    Bed,
    Doctor,
    Patient,
    Room,
    Visit,
)


class DoctorIssuerTests(TestCase):
    template = "includes/doctor_issuer.html"

    @override("en")
    def test_selected_issuer_not_booked_doctor_or_reception(self):
        reception = get_user_model().objects.create_user(username="reception")
        booked = Doctor.objects.create(first_name="Ana", last_name="Pop", stamp_code="0099")
        issuer = Doctor.objects.create(
            first_name="Anca", last_name="Pop", specialization="Cardiologist",
            professional_title="Medic primar", stamp_code="0012",
        )
        issuer.refresh_from_db()
        context = {"user": reception, "doctor": booked, "issuer": issuer}
        html = render_to_string(self.template, context)
        for value in ("Anca Pop", "Cardiologist", "Medic primar", "0012"):
            self.assertIn(value, html)
        for value in ("Ana Pop", "0099", "reception", "alert-warning"):
            self.assertNotIn(value, html)
        issuer.stamp_code = "0013"
        issuer.save()
        self.assertEqual(issuer.history.earliest("history_id").stamp_code, "0012")

    @override("ro")
    def test_legacy_and_unselected_doctor_warn(self):
        doctor = Doctor.objects.create(first_name="Ana", last_name="Pop")
        self.assertIn("Lipsesc", render_to_string(self.template, {"issuer": doctor}))
        doctor.professional_title = "Medic specialist"
        self.assertIn("Lipsesc", render_to_string(self.template, {"issuer": doctor}))
        html = render_to_string(self.template, {"doctor": doctor})
        self.assertIn("Selectați", html)
        self.assertNotIn("Ana Pop", html)


class RoomModelTest(TestCase):
    def test_room_str_returns_name_with_type(self):
        room = Room(name="Cardiology A", location="Floor 3")
        self.assertEqual(str(room), "Cardiology A")

    def test_room_location_optional(self):
        room = Room.objects.create(name="102")
        self.assertEqual(room.location, "")

    def test_visit_can_be_created_with_room(self):
        patient = Patient.objects.create(
            first_name="Tom", last_name="Hill", date_of_birth=None
        )
        doctor = Doctor.objects.create(first_name="Sara", last_name="Reed")
        room = Room.objects.create(name="101", location="Wing B")
        visit = Visit.objects.create(
            patient=patient,
            start_time=datetime.fromisoformat("2026-03-21T09:00Z"),
            duration=15,
            reason="Check-up",
            doctor=doctor,
            room=room,
        )
        self.assertEqual(visit.room, room)

    def test_visit_room_mandatory(self):
        from django.db.utils import IntegrityError

        patient = Patient.objects.create(
            first_name="Sue", last_name="Cole", date_of_birth=None
        )
        doctor = Doctor.objects.create(first_name="Ben", last_name="Ford")
        with self.assertRaises(IntegrityError):
            Visit.objects.create(
                patient=patient,
                start_time=datetime.fromisoformat("2026-03-21T10:00Z"),
                duration=20,
                reason="No room assigned",
                doctor=doctor,
            )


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


class RoomTypeTest(TestCase):
    def test_room_default_type_is_examination(self):
        room = Room.objects.create(name="E-101")
        self.assertEqual(room.room_type, "examination")

    def test_room_type_ward(self):
        room = Room.objects.create(name="W-201", room_type="ward")
        self.assertEqual(room.room_type, "ward")
