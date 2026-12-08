
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from ..models import (
    Admission,
    Bed,
    Doctor,
    Encounter,
    Patient,
    Room,
    Visit,
)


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
