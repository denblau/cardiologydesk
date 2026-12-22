from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from ..forms import VisitForm
from ..models import (
    Admission,
    AuditLog,
    Bed,
    Doctor,
    Encounter,
    Patient,
    Room,
    Visit,
)


class VisitFormTest(TestCase):
    def test_incomplete_visit_has_no_end_time(self):
        self.assertIsNone(Visit(start_time=None).end_time)

    def test_patient_choice_label_includes_pk_and_full_name(self):
        patient = Patient.objects.create(
            first_name="Jane", last_name="Doe", date_of_birth=None
        )

        form = VisitForm()
        label = form.fields["patient"].label_from_instance(patient)
        self.assertEqual(label, f"{patient.pk} - Jane Doe")

    def test_visit_form_template_renders_patient_datalist(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        User.objects.create_user(username="doctor", password="pass1234")
        Patient.objects.create(first_name="Jane", last_name="Doe", date_of_birth=None)

        self.client.login(username="doctor", password="pass1234")
        response = self.client.get("/visit/new/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="id_patient"')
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
        self.doctor = Doctor.objects.create(first_name="Doc", last_name="Smith")
        self.room = Room.objects.create(name="Exam Room Search", room_type="examination")
        self.patient_a = Patient.objects.create(
            first_name="Alice", last_name="Brown", date_of_birth=None
        )
        self.patient_b = Patient.objects.create(
            first_name="Bob", last_name="Clark", date_of_birth=None
        )
        self.visit_a = Visit.objects.create(
            patient=self.patient_a,
            start_time=datetime.fromisoformat("2026-01-10T10:00Z"),
            duration=20,
            reason="Alice visit",
            doctor=self.doctor,
            room=self.room,
        )
        self.visit_b = Visit.objects.create(
            patient=self.patient_b,
            start_time=datetime.fromisoformat("2026-01-11T11:00Z"),
            duration=30,
            reason="Bob visit",
            doctor=self.doctor,
            room=self.room,
        )
        self.client.login(username="searcher", password="pass1234")

    def test_search_by_patient_first_name_returns_match(self):
        response = self.client.get("/visits/", {"q": "alice"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Alice")
        self.assertNotContains(response, "Bob")

    def test_search_by_patient_last_name_returns_match(self):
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
            first_name="Dora", last_name="Pulse", user=self.doctor_user
        )
        self.other_doctor = Doctor.objects.create(first_name="Otto", last_name="Beat")
        self.patient = Patient.objects.create(first_name="Pia", last_name="Tient")
        self.other_patient = Patient.objects.create(first_name="Ola", last_name="Next")
        self.room = Room.objects.create(name="Exam 66", room_type="examination")
        self.room2 = Room.objects.create(name="Exam 67", room_type="examination")
        self.ward = Room.objects.create(name="Ward 66", room_type="ward")
        self.bed = Bed.objects.create(label="W66-1", room=self.ward)
        self.now = timezone.localtime().replace(second=0, microsecond=0)
        self.slot = self.now.replace(hour=10, minute=0)
        self.client.login(username="desk66", password="pass1234")

    def _visit(self, when=None, patient=None, doctor=None, room=None, **kwargs):
        return Visit.objects.create(
            patient=patient or self.patient,
            doctor=doctor or self.doctor,
            room=room or self.room,
            start_time=when or self.slot,
            duration=30,
            **kwargs,
        )

    def _clashing_visit(self):
        """Same room, doctor slot; different patient."""
        return Visit(
            patient=self.other_patient,
            doctor=self.doctor,
            room=self.room,
            start_time=self.slot,
            duration=30,
            reason="x",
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
            patient=self.patient,
            doctor=self.other_doctor,
            room=self.room2,
            start_time=self.slot,
            duration=30,
            reason="x",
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

    def test_admissions_still_block_the_admitted_patient(self):
        Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=self.slot,
        )
        with self.assertRaises(ValidationError) as error:
            self._visit_unsaved_for_doctor().full_clean()
        self.assertEqual(set(error.exception.message_dict), {"patient"})

    def _visit_unsaved_for_doctor(self):
        return Visit(
            patient=self.patient,
            doctor=self.doctor,
            room=self.room,
            start_time=self.slot,
            duration=30,
            reason="x",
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
        visit.reason = "Patient called to cancel"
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
                patient=Patient.objects.create(first_name=f"P{hour}", last_name="Q"),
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


class VisitListOrderAndDatesTest(TestCase):
    """Visits list: newest first and a from/to date filter (review item 10)."""

    def setUp(self):
        user = get_user_model().objects.create_user(username="lister", password="pass1234")
        self.client.force_login(user)
        patient = Patient.objects.create(first_name="Ana", last_name="List")
        room = Room.objects.create(name="Cabinet L", room_type="examination")
        self.visits = [
            Visit.objects.create(
                patient=patient,
                room=room,
                start_time=datetime.fromisoformat(f"2026-03-{day:02d}T10:00+02:00"),
                duration=30,
            )
            for day in (1, 10, 20)
        ]

    def test_newest_first(self):
        response = self.client.get("/visits/")
        self.assertEqual(list(response.context["visits"]), self.visits[::-1])

    def test_date_range_includes_both_days(self):
        response = self.client.get("/visits/", {"from": "2026-03-10", "to": "2026-03-20"})
        self.assertEqual(list(response.context["visits"]), [self.visits[2], self.visits[1]])
        self.assertContains(response, 'value="2026-03-10"')

    def test_bad_dates_are_ignored(self):
        response = self.client.get("/visits/", {"from": "2026-02-30", "to": "junk"})
        self.assertEqual(len(response.context["visits"]), 3)

    def test_reason_is_optional(self):
        self.assertFalse(VisitForm().fields["reason"].required)
