from datetime import date, datetime, time
from io import StringIO

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.forms import inlineformset_factory
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from simple_history.admin import SimpleHistoryAdmin

from ..admin import WorkingHoursFormSet
from ..models import Admission, Bed, Doctor, Leave, Patient, Room, Visit, Weekday, WorkingHours


def local(*args):
    return timezone.make_aware(datetime(*args))


# 2027-01-04 is a Monday.
MONDAY = (2027, 1, 4)
SATURDAY = (2027, 1, 9)


class AvailabilityTestBase(TestCase):
    def setUp(self):
        self.doctor = Doctor.objects.create(first_name="Ion", last_name="Rusu")
        self.room = Room.objects.create(name="Cabinet H", room_type=Room.RoomType.EXAMINATION)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Hours")
        for day in range(5):
            WorkingHours.objects.create(doctor=self.doctor, weekday=day, start=time(8), end=time(12))
        WorkingHours.objects.create(doctor=self.doctor, weekday=Weekday.MONDAY, start=time(14), end=time(18))

    def visit(self, start, duration=30, doctor=None, **extra):
        return Visit(
            patient=self.patient, room=self.room, doctor=doctor or self.doctor,
            start_time=start, duration=duration, **extra,
        )


class VisitAvailabilityTest(AvailabilityTestBase):
    def test_visit_inside_hours_is_accepted(self):
        self.visit(local(*MONDAY, 9, 0)).full_clean()
        self.visit(local(*MONDAY, 11, 30)).full_clean()  # ends exactly at 12:00
        self.visit(local(*MONDAY, 14, 0)).full_clean()  # second block

    def test_visit_outside_hours_is_refused_with_the_hours(self):
        with self.assertRaises(ValidationError) as ctx:
            self.visit(local(*MONDAY, 12, 30)).full_clean()
        message = " ".join(ctx.exception.messages)
        self.assertIn("Dr. Ion Rusu works 08:00–12:00, 14:00–18:00 on Monday", message)
        self.assertIn("12:30–13:00", message)

    def test_visit_running_past_the_end_is_refused(self):
        with self.assertRaises(ValidationError):
            self.visit(local(*MONDAY, 11, 45)).full_clean()

    def test_day_without_hours_is_refused(self):
        with self.assertRaises(ValidationError) as ctx:
            self.visit(local(*SATURDAY, 9, 0)).full_clean()
        self.assertIn("doesn't work on Saturday", " ".join(ctx.exception.messages))

    def test_leave_is_refused_with_dates_and_reason(self):
        Leave.objects.create(
            doctor=self.doctor, start_date=date(2027, 1, 4), end_date=date(2027, 1, 8), reason="Holiday"
        )
        with self.assertRaises(ValidationError) as ctx:
            self.visit(local(*MONDAY, 9, 0)).full_clean()
        self.assertEqual(
            ctx.exception.messages,
            ["Dr. Ion Rusu is on leave from 2027-01-04 to 2027-01-08. (Holiday)"],
        )

    def test_doctor_without_hours_has_no_restriction(self):
        other = Doctor.objects.create(first_name="Free", last_name="Doc")
        self.visit(local(*SATURDAY, 22, 0), doctor=other).full_clean()

    def test_visit_without_doctor_is_not_checked(self):
        visit = self.visit(local(*SATURDAY, 9, 0))
        visit.doctor = None
        visit.clean()

    def test_unchanged_visit_stays_editable_after_hours_change(self):
        visit = self.visit(local(*MONDAY, 9, 0), reason="Old")
        visit.full_clean()
        visit.save()
        WorkingHours.objects.filter(doctor=self.doctor).update(start=time(10))
        visit.reason = "Corrected"
        visit.full_clean()
        visit.start_time = local(*MONDAY, 9, 30)
        with self.assertRaises(ValidationError):
            visit.full_clean()

    def test_admissions_ignore_doctor_hours(self):
        ward = Room.objects.create(name="Ward H", room_type=Room.RoomType.WARD)
        admission = Admission(
            patient=self.patient, doctor=self.doctor, bed=Bed.objects.create(label="H-1", room=ward),
            admission_date=local(*SATURDAY, 22, 0), duration=12,
        )
        admission.full_clean()

    def test_visit_form_shows_the_reason(self):
        user = get_user_model().objects.create_user(username="desk", password="pw-12345!")
        self.client.force_login(user)
        response = self.client.post(reverse("visit_new"), {
            "patient": self.patient.pk, "start_time": "2027-01-09T09:00", "duration": 30,
            "doctor": self.doctor.pk, "room": self.room.pk,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Dr. Ion Rusu doesn&#x27;t work on Saturday.")
        self.assertFalse(Visit.objects.exists())


class WorkingHoursModelTest(AvailabilityTestBase):
    def test_overlapping_blocks_are_refused(self):
        block = WorkingHours(doctor=self.doctor, weekday=Weekday.MONDAY, start=time(11), end=time(15))
        with self.assertRaises(ValidationError):
            block.full_clean()

    def test_end_must_follow_start(self):
        block = WorkingHours(doctor=self.doctor, weekday=Weekday.SUNDAY, start=time(12), end=time(9))
        with self.assertRaises(ValidationError):
            block.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            block.save()

    def test_leave_dates_must_be_in_order(self):
        leave = Leave(doctor=self.doctor, start_date=date(2027, 2, 2), end_date=date(2027, 2, 1))
        with self.assertRaises(ValidationError):
            leave.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            leave.save()

    def test_admin_formset_refuses_overlaps_added_together(self):
        FormSet = inlineformset_factory(
            Doctor, WorkingHours, formset=WorkingHoursFormSet, fields=["weekday", "start", "end"], extra=2
        )
        other = Doctor.objects.create(first_name="New", last_name="Doc")
        data = {
            "working_hours-TOTAL_FORMS": "2", "working_hours-INITIAL_FORMS": "0",
            "working_hours-0-weekday": "2", "working_hours-0-start": "08:00", "working_hours-0-end": "12:00",
            "working_hours-1-weekday": "2", "working_hours-1-start": "11:00", "working_hours-1-end": "13:00",
        }
        formset = FormSet(data, instance=other, prefix="working_hours")
        self.assertFalse(formset.is_valid())
        data["working_hours-1-weekday"] = "3"
        self.assertTrue(FormSet(data, instance=other, prefix="working_hours").is_valid())

    def test_admin_keeps_history_and_edits_on_the_doctor_page(self):
        self.assertIsInstance(admin.site._registry[WorkingHours], SimpleHistoryAdmin)
        self.assertIsInstance(admin.site._registry[Leave], SimpleHistoryAdmin)
        inline_models = {inline.model for inline in admin.site._registry[Doctor].inlines}
        self.assertEqual(inline_models, {WorkingHours, Leave})


class SeedWorkingHoursCommandTest(TestCase):
    def test_adds_weekdays_only_for_doctors_without_hours(self):
        new = Doctor.objects.create(first_name="New", last_name="Doc")
        busy = Doctor.objects.create(first_name="Busy", last_name="Doc")
        WorkingHours.objects.create(doctor=busy, weekday=Weekday.SATURDAY, start=time(9), end=time(13))
        call_command("seed_working_hours", stdout=StringIO())
        self.assertEqual(
            list(new.working_hours.values_list("weekday", "start", "end")),
            [(day, time(8), time(16)) for day in range(5)],
        )
        self.assertEqual(busy.working_hours.count(), 1)
        call_command("seed_working_hours", stdout=StringIO())
        self.assertEqual(new.working_hours.count(), 5)

    def test_custom_times_and_bad_input(self):
        doctor = Doctor.objects.create(first_name="A", last_name="B")
        call_command("seed_working_hours", "--start", "09:00", "--end", "17:30", stdout=StringIO())
        self.assertEqual(doctor.working_hours.first().end, time(17, 30))
        with self.assertRaises(CommandError):
            call_command("seed_working_hours", "--start", "18:00", "--end", "08:00", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("seed_working_hours", "--start", "nine", stdout=StringIO())


class ScheduleShadingTest(AvailabilityTestBase):
    def setUp(self):
        super().setUp()
        user = get_user_model().objects.create_user(username="sched", password="pw-12345!")
        self.client.force_login(user)
        Leave.objects.create(doctor=self.doctor, start_date=date(2027, 1, 7), end_date=date(2027, 1, 8), reason="Congress")

    def events(self, resource):
        response = self.client.get(reverse("schedule_events"), {
            "start": "2027-01-04T00:00:00", "end": "2027-01-11T00:00:00", "resource": resource,
        })
        return response.json()

    def test_doctor_filter_shades_off_hours_and_leave(self):
        events = self.events(f"doctor:{self.doctor.pk}")
        hours = [e for e in events if e.get("display") == "inverse-background"]
        self.assertEqual(len(hours), 6)  # 5 mornings + Monday afternoon
        self.assertIn(
            {"start": "2027-01-04T14:00:00", "end": "2027-01-04T18:00:00"},
            [{"start": e["start"], "end": e["end"]} for e in hours],
        )
        self.assertTrue(all(e["groupId"] == "working-hours" for e in hours))
        leave = [e for e in events if e.get("display") == "background"]
        self.assertEqual(
            leave, [{
                "title": "On leave: Congress", "start": "2027-01-07", "end": "2027-01-09",
                "allDay": True, "display": "background", "color": leave[0]["color"],
            }],
        )

    def test_no_shading_without_a_single_doctor(self):
        self.assertEqual(self.events(""), [])
        self.assertEqual(self.events(f"room:{self.room.pk}"), [])
        free = Doctor.objects.create(first_name="Free", last_name="Doc")
        self.assertEqual(self.events(f"doctor:{free.pk}"), [])
