from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils.http import urlencode

from ..forms import VisitForm
from ..models import Doctor, Encounter, Patient, Room, Visit, VisitNote


@skipUnlessDBFeature("has_select_for_update")
class RecallConcurrencyTests(TransactionTestCase):
    """Needs real row locks, so it runs on PostgreSQL and is skipped on SQLite."""

    def test_simultaneous_bookings_of_one_recall_create_one_visit(self):
        staff = get_user_model().objects.create_user(username="reception")
        patient = Patient.objects.create(first_name="Ana", last_name="Example")
        rooms = [Room.objects.create(name=f"Room {n}", room_type=Room.RoomType.EXAMINATION) for n in (1, 2)]
        visit = Visit.objects.create(patient=patient, room=rooms[0], start_time=datetime(2026, 6, 1, 9, tzinfo=UTC))
        note = VisitNote.objects.create(visit=visit, follow_up_date=date(2030, 6, 15))
        url = f"{reverse('visit_new')}?recall={note.recalls.get().pk}"
        doctors = [Doctor.objects.create(first_name="Doc", last_name=str(n)) for n in (1, 2)]
        ready = Barrier(2)

        def book(index):
            client = Client()
            client.force_login(staff)
            ready.wait(timeout=10)
            try:
                return client.post(url, {
                    "patient": patient.pk, "room": rooms[index].pk, "doctor": doctors[index].pk,
                    "start_time": f"2030-06-{15 + index}T10:00", "duration": 30,
                }).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(book, (0, 1)))
        self.assertEqual(results, [302, 409])
        self.assertEqual(Visit.objects.filter(recall__isnull=False).count(), 1)


class RecallQueueTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user(username="reception")
        cls.patient = Patient.objects.create(first_name="Ana", last_name="RecallExample")
        cls.other_patient = Patient.objects.create(first_name="Dan", last_name="ArchivedExample")
        cls.doctor = Doctor.objects.create(first_name="Ion", last_name="PrimaryExample")
        cls.other_doctor = Doctor.objects.create(first_name="Eva", last_name="CoverExample")
        cls.room = Room.objects.create(name="Recall room", room_type=Room.RoomType.EXAMINATION)

    def setUp(self):
        # Fixtures are dated June 2026; past bookings are treated differently.
        clock = patch("django.utils.timezone.now", return_value=datetime(2026, 6, 10, 6, tzinfo=UTC))
        clock.start()
        self.addCleanup(clock.stop)
        self.client.force_login(self.staff)
        self.url = "/desk/follow-ups/"

    def add_note(self, due_on, day=1, patient=None, doctor=None):
        visit = Visit.objects.create(
            patient=patient or self.patient, doctor=doctor or self.doctor, room=self.room,
            start_time=datetime(2026, 6, day, 9, tzinfo=UTC),
        )
        return VisitNote.objects.create(visit=visit, follow_up_date=due_on, plan="Private clinical content")

    def test_desk_links_to_clinic_wide_bucharest_date_queue(self):
        self.add_note(date(2026, 6, 14))
        self.add_note(date(2026, 6, 15), day=2, doctor=self.other_doctor)
        self.add_note(date(2026, 6, 16), day=3)
        self.add_note(None, day=4)
        self.add_note(date(2026, 6, 14), day=5, patient=self.other_patient)
        Patient.objects.filter(pk=self.other_patient.pk).update(is_archived=True)
        self.assertContains(self.client.get(reverse("desk")), f'href="{self.url}"')
        with patch("django.utils.timezone.now", return_value=datetime(2026, 6, 14, 21, 5, tzinfo=UTC)):
            self.client.force_login(self.staff)
            response = self.client.get(self.url)
            self.assertEqual(response.context["today"], date(2026, 6, 15))
            for label in ("Overdue", "Due today", "Upcoming", "PrimaryExample", "CoverExample"):
                self.assertContains(response, label)
            self.assertContains(response, "RecallExample", count=3)
            self.assertNotContains(response, "ArchivedExample")
            self.assertNotContains(response, "Private clinical content")
            filtered = self.client.get(self.url, {"doctor": self.other_doctor.pk, "from": "2026-06-15"})
            self.assertContains(filtered, "RecallExample", count=1)
            self.assertNotContains(filtered, "PrimaryExample</td>")
            self.assertContains(self.client.get(self.url, {"to": "2026-06-14"}), "RecallExample", count=1)

    def test_hand_recorded_completion_is_not_reopened_by_the_stale_booking(self):
        note = self.add_note(date(2026, 6, 15))
        self.book(self.follow_up_url(note))
        booking = Visit.objects.latest("pk")
        recall = note.recalls.get()
        with patch("django.utils.timezone.now", return_value=datetime(2026, 6, 16, 6, tzinfo=UTC)):
            self.client.force_login(self.staff)
            self.client.post(f"{self.url}{recall.pk}/resolve/", {"state": "completed"})
            recall.refresh_from_db()
            closed_at = recall.resolved_at
            status_url = reverse("visit_status", args=[booking.pk])
            for status in ("checked_in", "in_progress", "completed", "in_progress"):
                self.client.post(status_url, {"status": status})
        recall.refresh_from_db()
        self.assertEqual((recall.state, recall.resolved_at, recall.resolved_by), ("completed", closed_at, self.staff))

    def test_partial_saves_do_not_move_the_calendar_slot_back(self):
        note = self.add_note(date(2026, 6, 15))
        stale = Visit.objects.get(pk=note.visit_id)
        current = Visit.objects.get(pk=note.visit_id)
        current.start_time = datetime(2026, 6, 20, 9, tzinfo=UTC)
        current.save()
        stale.reason = "Updated reason"
        stale.save(update_fields=["reason"])
        stale.set_status(Visit.STATUS_CHECKED_IN)
        self.assertEqual(Encounter.objects.get(visit=current).start_time, current.start_time)

    def test_booking_an_overdue_recall_does_not_prefill_a_past_date(self):
        note = self.add_note(date(2026, 6, 3))
        self.assertIn(urlencode({"start_time": "2026-06-10T12:00"}), self.follow_up_url(note))

    def test_queue_query_count_does_not_grow_with_rows(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(self.url)
            return len(queries)

        self.add_note(date(2026, 6, 15))
        self.client.get(self.url)
        one = count()
        for day in (2, 3, 4):
            self.add_note(date(2026, 6, 15), day=day)
        self.assertEqual(count(), one)

    def test_queue_requires_login(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def book(self, url=None, **overrides):
        return self.client.post(url or reverse("visit_new"), {
            "patient": self.patient.pk, "doctor": self.doctor.pk, "room": self.room.pk,
            "start_time": "2026-06-15T10:00", "duration": 30, **overrides,
        })

    def follow_up_url(self, note):
        return self.client.get(reverse("visit_notes", args=[note.visit_id])).context["follow_up_url"]

    def test_only_explicit_booking_clears_recall_and_cancel_allows_rebooking(self):
        note = self.add_note(date(2026, 6, 15))
        self.assertEqual(self.book().status_code, 302)
        self.assertContains(self.client.get(self.url), "RecallExample")
        link = self.follow_up_url(note)
        conflict = self.book(link)
        self.assertEqual(conflict.status_code, 200)
        self.assertTrue(conflict.context["form"].errors)
        self.assertContains(self.client.get(self.url), "RecallExample")
        self.assertEqual(self.book(link, start_time="2026-06-15T11:00").status_code, 302)
        self.assertNotContains(self.client.get(self.url), "RecallExample")
        self.assertEqual(self.book(link, start_time="2026-06-15T12:00").status_code, 409)
        booking = Visit.objects.latest("pk")
        status_url = reverse("visit_status", args=[booking.pk])
        self.client.post(status_url, {"status": Visit.STATUS_CANCELLED})
        self.assertContains(self.client.get(self.url), "RecallExample")
        self.assertEqual(self.book(self.follow_up_url(note), start_time="2026-06-15T12:00").status_code, 302)
        self.client.post(status_url, {"status": Visit.STATUS_SCHEDULED})
        self.assertNotContains(self.client.get(self.url), "RecallExample")

    def test_explicit_booking_cannot_be_moved_to_another_patient(self):
        note = self.add_note(date(2026, 6, 15))
        link = self.follow_up_url(note)
        self.assertEqual(self.book(link, patient=self.other_patient.pk).status_code, 200)
        self.assertEqual(Visit.objects.count(), 1)
        self.assertEqual(self.book(link).status_code, 302)
        edit = reverse("visit_edit", args=[Visit.objects.latest("pk").pk])
        self.assertEqual(self.book(edit, patient=self.other_patient.pk).status_code, 200)
        self.assertEqual(Visit.objects.latest("pk").patient, self.patient)

    def test_new_due_date_supersedes_old_recall_and_invalidates_old_booking_link(self):
        note = self.add_note(date(2026, 6, 15))
        old_link = self.follow_up_url(note)
        self.assertEqual(self.book(old_link).status_code, 302)
        notes_url = reverse("visit_notes", args=[note.visit_id])
        for _ in range(2):
            self.assertEqual(self.client.post(notes_url, {"follow_up_date": "2026-06-18"}).status_code, 302)
        self.assertContains(self.client.get(self.url), "RecallExample", count=1)
        self.assertContains(self.client.get(self.url), "2026-06-18")
        self.assertIn(urlencode({"start_time": "2026-06-18T12:00"}), self.follow_up_url(note))
        self.assertEqual(self.book(old_link, start_time="2026-06-15T12:00").status_code, 409)
        old = note.recalls.get(state="superseded")
        self.assertEqual(old.resolved_by, self.staff)
        self.assertIsNotNone(old.resolved_at)
        self.assertEqual(note.recalls.count(), 2)

    def test_decline_records_actor_and_does_not_reopen_on_repeated_note_save(self):
        note = self.add_note(date(2026, 6, 15))
        recall = note.recalls.get()
        url = f"{self.url}{recall.pk}/resolve/"
        self.assertContains(self.client.get(self.url), f'action="{url}"')
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {"state": "declined"}).status_code, 302)
        note.save()
        recall.refresh_from_db()
        self.assertEqual(recall.state, "declined")
        self.assertEqual(recall.resolved_by, self.staff)
        self.assertIsNotNone(recall.resolved_at)
        self.assertNotContains(self.client.get(self.url), "RecallExample")
        self.assertContains(self.client.get(reverse("visit_notes", args=[note.visit_id])), "Patient declined")

    def test_no_show_returns_to_queue_and_completed_visit_records_actor(self):
        note = self.add_note(date(2026, 6, 15))
        self.book(self.follow_up_url(note))
        first = Visit.objects.latest("pk")
        self.client.post(reverse("visit_status", args=[first.pk]), {"status": Visit.STATUS_NO_SHOW})
        self.assertContains(self.client.get(self.url), "RecallExample")
        self.book(self.follow_up_url(note))
        second = Visit.objects.latest("pk")
        status_url = reverse("visit_status", args=[second.pk])
        for status in (Visit.STATUS_CHECKED_IN, Visit.STATUS_IN_PROGRESS, Visit.STATUS_COMPLETED):
            self.client.post(status_url, {"status": status})
        recall = note.recalls.get()
        self.assertEqual(recall.state, "completed")
        self.assertEqual(recall.resolved_by, self.staff)
        self.assertIsNotNone(recall.resolved_at)
        self.client.post(status_url, {"status": Visit.STATUS_IN_PROGRESS})
        recall.refresh_from_db()
        self.assertEqual(recall.state, "open")
        self.assertContains(self.client.get(self.url), "No follow-ups need scheduling.")

    def test_past_booking_never_updated_returns_for_review(self):
        note = self.add_note(date(2026, 6, 15))
        self.book(self.follow_up_url(note))
        booking = Visit.objects.latest("pk")
        with patch("django.utils.timezone.now", return_value=datetime(2026, 6, 15, 18, tzinfo=UTC)):
            self.client.force_login(self.staff)
            self.assertNotContains(self.client.get(self.url), "RecallExample")
        with patch("django.utils.timezone.now", return_value=datetime(2026, 6, 16, 6, tzinfo=UTC)):
            self.client.force_login(self.staff)  # the session expired overnight
            response = self.client.get(self.url)
            self.assertContains(response, "RecallExample", count=1)
            self.assertContains(response, "Booking not updated")
            self.assertContains(response, reverse("visit_status", args=[booking.pk]))
            self.assertNotContains(response, "Book follow-up")

    def test_staff_can_record_completion_or_supersession_without_linked_booking(self):
        for day, state in ((1, "completed"), (2, "superseded")):
            with self.subTest(state=state):
                note = self.add_note(date(2026, 6, 15), day=day)
                recall = note.recalls.get()
                url = f"{self.url}{recall.pk}/resolve/"
                self.assertEqual(self.client.post(url, {"state": "open"}).status_code, 400)
                self.assertEqual(self.client.post(url, {"state": state}).status_code, 302)
                note.save()
                recall.refresh_from_db()
                self.assertEqual((recall.state, recall.resolved_by), (state, self.staff))
                self.assertIsNotNone(recall.resolved_at)
                self.assertEqual(note.recalls.count(), 1)

    def test_changed_date_keeps_completed_record(self):
        note = self.add_note(date(2026, 6, 15))
        recall = note.recalls.get()
        self.client.post(f"{self.url}{recall.pk}/resolve/", {"state": "completed"})
        note.follow_up_date = date(2026, 9, 1)
        note.save()
        self.assertEqual(
            list(note.recalls.order_by("pk").values_list("state", flat=True)), ["completed", "open"],
        )

    def test_two_doctors_following_one_patient_are_booked_independently(self):
        first = self.add_note(date(2026, 6, 15))
        self.add_note(date(2026, 6, 20), day=2, doctor=self.other_doctor)
        self.add_note(None, day=3)
        self.assertContains(self.client.get(self.url), "RecallExample", count=2)
        self.book(self.follow_up_url(first))
        response = self.client.get(self.url)
        self.assertContains(response, "RecallExample", count=1)
        self.assertContains(response, "2026-06-20")

    def test_edit_does_not_overwrite_a_concurrent_status_change(self):
        self.add_note(date(2026, 6, 15))
        visit = Visit.objects.latest("pk")
        original = VisitForm.is_valid

        def cancel_during_validation(form):
            valid = original(form)
            Visit.objects.filter(pk=visit.pk).update(status=Visit.STATUS_CANCELLED)
            return valid

        with patch.object(VisitForm, "is_valid", cancel_during_validation):
            response = self.book(reverse("visit_edit", args=[visit.pk]), start_time="2026-06-01T12:00")
        self.assertEqual(response.status_code, 302)
        visit.refresh_from_db()
        self.assertEqual(visit.status, Visit.STATUS_CANCELLED)
