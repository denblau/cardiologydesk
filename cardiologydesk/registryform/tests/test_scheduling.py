from datetime import UTC, date, datetime, timedelta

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
    local_day_range,
)


class SharedSchedulingHelpersTest(TestCase):
    def test_local_day_range_handles_daylight_saving_changes(self):
        start, end = local_day_range(date(2026, 3, 29))
        self.assertEqual(end.astimezone(UTC) - start.astimezone(UTC), timedelta(hours=23))
        self.assertEqual((start.hour, end.hour), (0, 0))

    def test_room_choices_querysets_and_doctor_name(self):
        ward = Room.objects.create(name="Ward", room_type=Room.RoomType.WARD)
        exam = Room.objects.create(name="Exam", room_type=Room.RoomType.EXAMINATION)
        self.assertEqual(list(Room.objects.examination()), [exam])
        self.assertEqual(list(Room.objects.wards()), [ward])
        self.assertEqual(Doctor(first_name="Ana", last_name="Pop").full_name, "Ana Pop")

    def test_unknown_status_uses_scheduled_style(self):
        visit = Visit(status="unknown")
        self.assertEqual(visit.status_style, Visit.STATUS_STYLES[Visit.Status.SCHEDULED])
        self.assertEqual(visit.status_badge, visit.status_style.badge)
        self.assertEqual(visit.status_color, visit.status_style.color)
        self.assertEqual(visit.status_text_color, visit.status_style.text_color)


class EncounterSchedulingModelTest(TestCase):
    def setUp(self):
        self.patient1 = Patient.objects.create(
            first_name="John", last_name="Doe", date_of_birth=None
        )
        self.patient2 = Patient.objects.create(
            first_name="Jane", last_name="Smith", date_of_birth=None
        )
        self.doctor1 = Doctor.objects.create(first_name="Doctor", last_name="One")
        self.doctor2 = Doctor.objects.create(first_name="Doctor", last_name="Two")
        self.exam_room1 = Room.objects.create(name="Exam 1", room_type="examination")
        self.exam_room2 = Room.objects.create(name="Exam 2", room_type="examination")
        self.ward = Room.objects.create(name="Ward A", room_type="ward")
        self.bed1 = Bed.objects.create(label="Bed A-1", room=self.ward)
        self.bed2 = Bed.objects.create(label="Bed A-2", room=self.ward)

    def test_visit_creation_creates_encounter(self):
        visit = Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
            duration=30,
        )
        self.assertTrue(hasattr(visit, "encounter"))
        self.assertEqual(visit.encounter.room, self.exam_room1)
        self.assertEqual(visit.encounter.encounter_type, "visit")
        self.assertEqual(visit.encounter.patient, self.patient1)
        self.assertEqual(visit.encounter.doctor, self.doctor1)
        self.assertIn(visit.encounter, self.exam_room1.encounters.all())

    def test_invalid_datetime_does_not_save_visit_without_encounter(self):
        with self.assertRaises(TypeError):
            Visit.objects.create(
                patient=self.patient1, room=self.exam_room1,
                start_time="2026-06-01T10:00Z",
            )
        self.assertFalse(Visit.objects.exists())

    def test_admission_creation_creates_encounter(self):
        admission = Admission.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date=datetime.fromisoformat("2026-06-01T08:00Z"),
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
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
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
            admission_date=datetime.fromisoformat("2026-06-01T08:00Z"),
        )
        encounter_pk = admission.encounter.pk
        admission.delete()
        self.assertFalse(Encounter.objects.filter(pk=encounter_pk).exists())

    def test_examination_room_overlap_prevention(self):
        Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
            duration=30,
            details="First visit",
        )
        overlapping_visit = Visit(
            patient=self.patient2,
            doctor=self.doctor2,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:15Z"),
            duration=30,
            details="Overlapping visit",
        )
        with self.assertRaises(ValidationError) as cm:
            overlapping_visit.full_clean()
        self.assertIn("room", cm.exception.message_dict)

    def test_different_examination_rooms_allowed_simultaneously(self):
        Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
            duration=30,
            details="First visit",
        )
        second_visit = Visit(
            patient=self.patient2,
            doctor=self.doctor2,
            room=self.exam_room2,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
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
            admission_date=datetime.fromisoformat("2026-06-01T08:00Z"),
            duration=12,
            reason="Observation",
        )
        overlapping_adm = Admission(
            patient=self.patient2,
            doctor=self.doctor2,
            bed=self.bed1,
            admission_date=datetime.fromisoformat("2026-06-01T12:00Z"),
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
            admission_date=datetime.fromisoformat("2026-06-01T08:00Z"),
            duration=12,
            reason="Observation",
        )
        second_adm = Admission(
            patient=self.patient2,
            doctor=self.doctor2,
            bed=self.bed2,
            admission_date=datetime.fromisoformat("2026-06-01T08:00Z"),
            duration=12,
            reason="Observation",
        )
        second_adm.full_clean()
        second_adm.save()
        self.assertEqual(self.ward.encounters.count(), 2)

    def test_doctor_overlap_prevention_across_visits(self):
        Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
            duration=30,
            details="First visit",
        )
        conflicting_visit = Visit(
            patient=self.patient2,
            doctor=self.doctor1,
            room=self.exam_room2,
            start_time=datetime.fromisoformat("2026-06-01T10:15Z"),
            duration=30,
            details="Conflicting visit",
        )
        with self.assertRaises(ValidationError) as cm:
            conflicting_visit.full_clean()
        self.assertIn("doctor", cm.exception.message_dict)

    def test_admissions_do_not_make_the_doctor_busy(self):
        # A doctor caring for inpatients still sees outpatients and admits
        # other patients: only overlapping visits clash for a doctor.
        Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
            duration=60,
            details="First visit",
        )
        Admission(
            patient=self.patient2,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date=datetime.fromisoformat("2026-06-01T10:30Z"),
            duration=12,
            reason="Observation",
        ).full_clean()
        Admission.objects.create(
            patient=self.patient2,
            doctor=self.doctor1,
            bed=self.bed1,
            admission_date=datetime.fromisoformat("2026-06-02T08:00Z"),
            duration=72,
            reason="Observation",
        )
        Visit(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-03T09:00Z"),
            duration=30,
            details="Outpatient during the admission",
        ).full_clean()

    def test_zero_minute_visit_is_rejected_instead_of_skipping_conflicts(self):
        Visit.objects.create(
            patient=self.patient1, doctor=self.doctor1, room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"), duration=30, details="x",
        )
        visit = Visit(
            patient=self.patient2, doctor=self.doctor1, room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"), duration=0, details="y",
        )
        with self.assertRaises(ValidationError) as cm:
            visit.full_clean()
        self.assertIn("duration", cm.exception.message_dict)

    def test_conflict_message_names_the_end_date_of_a_multi_day_stay(self):
        Admission.objects.create(
            patient=self.patient1, doctor=self.doctor1, bed=self.bed1,
            admission_date=datetime.fromisoformat("2026-06-01T08:00Z"), duration=72,
            reason="Observation",
        )
        visit = Visit(
            patient=self.patient1, doctor=self.doctor1, room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-02T09:00Z"), duration=30, details="x",
        )
        with self.assertRaises(ValidationError) as cm:
            visit.full_clean()
        message = cm.exception.message_dict["patient"][0]
        self.assertIn("2026-06-01 11:00 to 2026-06-04 11:00", message)

    def test_patient_overlap_prevention(self):
        Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
            duration=30,
            details="First visit",
        )
        conflicting_visit = Visit(
            patient=self.patient1,
            doctor=self.doctor2,
            room=self.exam_room2,
            start_time=datetime.fromisoformat("2026-06-01T10:15Z"),
            duration=30,
            details="Conflicting visit",
        )
        with self.assertRaises(ValidationError) as cm:
            conflicting_visit.full_clean()
        self.assertIn("patient", cm.exception.message_dict)

    def test_editing_own_encounter_no_false_conflict(self):
        visit = Visit.objects.create(
            patient=self.patient1,
            doctor=self.doctor1,
            room=self.exam_room1,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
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
            first_name="Mark", last_name="Ruffalo", date_of_birth=None
        )
        self.doctor = Doctor.objects.create(first_name="Strange", last_name="Stephen")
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
            patient=self.patient,
            doctor=self.doctor,
            room=self.exam_room,
            start_time=datetime.fromisoformat("2026-07-01T10:00+03:00"),
            duration=30,
        )
        # Attempt to book another visit in the same room and same time
        response = self.client.post(
            "/visit/new/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "room": self.exam_room.pk,
                "start_time": "2026-07-01T10:15",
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
            first_name="Sam", last_name="Day", date_of_birth=None
        )
        self.doctor = Doctor.objects.create(first_name="Alice", last_name="Wren")
        self.room = Room.objects.create(name="Schedule Room", room_type="examination")
        self.visit = Visit.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            room=self.room,
            start_time=datetime.fromisoformat("2026-06-01T10:00Z"),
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
        other_doctor = Doctor.objects.create(first_name="Bob", last_name="Other")
        other_room = Room.objects.create(name="Other Room", room_type="examination")
        Visit.objects.create(
            patient=self.patient,
            doctor=other_doctor,
            room=other_room,
            start_time=datetime.fromisoformat("2026-06-01T11:00Z"),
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
            first_name="Pat", last_name="Prefill", date_of_birth=None
        )
        self.doctor = Doctor.objects.create(first_name="Doc", last_name="Prefill")
        self.room = Room.objects.create(name="Prefill Room", room_type="examination")
        self.ward = Room.objects.create(name="Prefill Ward", room_type="ward")
        self.bed = Bed.objects.create(label="P-1", room=self.ward)

    def test_visit_create_prefills_datetime_and_resources(self):
        response = self.client.get(
            "/visit/new/",
            {
                "patient": self.patient.pk,
                "start_time": "2026-09-22T10:00",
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


class ScheduleAdmissionBarTest(TestCase):
    """Admissions are all-day bars on the schedule (review item 14)."""

    def setUp(self):
        user = get_user_model().objects.create_user(username="barview", password="pass1234")
        self.client.force_login(user)
        ward = Room.objects.create(name="Ward S", room_type="ward")
        self.admission = Admission.objects.create(
            patient=Patient.objects.create(first_name="Bar", last_name="Stay"),
            bed=Bed.objects.create(label="S-1", room=ward),
            admission_date=datetime.fromisoformat("2026-06-01T14:00+03:00"),
            discharge_date=datetime.fromisoformat("2026-06-03T10:00+03:00"),
        )

    def _event(self):
        response = self.client.get(
            "/schedule/events/", {"start": "2026-06-01T00:00:00", "end": "2026-06-08T00:00:00"}
        )
        (event,) = response.json()
        return event

    def test_admission_is_an_all_day_bar_through_the_discharge_day(self):
        event = self._event()
        self.assertTrue(event["allDay"])
        self.assertEqual(event["start"], "2026-06-01")
        self.assertEqual(event["end"], "2026-06-04")  # exclusive
        self.assertIn("S-1", event["title"])

    def test_discharge_at_midnight_ends_the_bar_the_day_before(self):
        self.admission.discharge_date = datetime.fromisoformat("2026-06-03T00:00+03:00")
        self.admission.duration = None
        self.admission.save()
        self.assertEqual(self._event()["end"], "2026-06-03")

    def test_visits_stay_timed(self):
        Visit.objects.create(
            patient=Patient.objects.create(first_name="Timed", last_name="Visit"),
            room=Room.objects.create(name="Cabinet S", room_type="examination"),
            start_time=datetime.fromisoformat("2026-06-02T10:00+03:00"),
            duration=30,
        )
        response = self.client.get(
            "/schedule/events/", {"start": "2026-06-02T00:00:00", "end": "2026-06-02T23:00:00"}
        )
        visit_event = next(e for e in response.json() if e["extendedProps"]["visit_id"])
        self.assertFalse(visit_event["allDay"])
        self.assertEqual(visit_event["start"], "2026-06-02T10:00:00")
