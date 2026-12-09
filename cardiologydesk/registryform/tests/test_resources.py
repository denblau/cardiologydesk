from datetime import datetime

from django.test import TestCase

from ..models import (
    Bed,
    Doctor,
    Patient,
    Room,
    Visit,
)


class RoomModelTest(TestCase):
    def test_room_str_returns_name_with_type(self):
        room = Room(name="Cardiology A", location="Floor 3")
        self.assertEqual(str(room), "examination Cardiology A")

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
            details="Check-up",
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
                details="No room assigned",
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
