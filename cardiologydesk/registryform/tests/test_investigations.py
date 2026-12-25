from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from uuid import uuid4

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import ProtectedError
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from ..models import Doctor, Investigation, Patient, Room, Visit


@skipUnlessDBFeature("has_select_for_update")
class InvestigationConcurrencyTests(TransactionTestCase):
    """Needs real row locks, so it runs on PostgreSQL and is skipped on SQLite."""

    def test_simultaneous_replays_create_one_study(self):
        staff = get_user_model().objects.create_user(username="reception")
        patient = Patient.objects.create(first_name="Ana", last_name="Example")
        doctor = Doctor.objects.create(first_name="Ordering", last_name="Doctor")
        room = Room.objects.create(name="Exam room", room_type=Room.RoomType.EXAMINATION)
        visit = Visit.objects.create(patient=patient, room=room, start_time=datetime(2026, 5, 1, 9, tzinfo=UTC))
        data = {"kind": "echo", "ordering_doctor": doctor.pk, "reviewer": doctor.pk, "submission_id": uuid4()}
        ready = Barrier(2)

        def submit(_):
            client = Client()
            client.force_login(staff)
            ready.wait(timeout=10)
            try:
                return client.post(f"/visit/{visit.pk}/investigations/", data).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(submit, range(2))), [302, 302])
        self.assertEqual(Investigation.objects.count(), 1)


class InvestigationRequestTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = get_user_model().objects.create_user(username="reception")
        cls.patient = Patient.objects.create(first_name="Ana", last_name="Example")
        cls.other = Patient.objects.create(first_name="Dan", last_name="Example")
        cls.orderer = Doctor.objects.create(first_name="Ordering", last_name="Doctor")
        cls.reviewer = Doctor.objects.create(first_name="Reviewing", last_name="Doctor")
        room = Room.objects.create(name="Exam room", room_type=Room.RoomType.EXAMINATION)
        cls.visit = Visit.objects.create(
            patient=cls.patient, doctor=cls.orderer, room=room, start_time=datetime(2026, 5, 1, 9, tzinfo=UTC),
        )

    def setUp(self):
        self.url = f"/visit/{self.visit.pk}/investigations/"
        self.client.force_login(self.staff)

    def request_study(self, kind, *, submission=None):
        return self.client.post(self.url, {
            "kind": kind,
            "ordering_doctor": self.orderer.pk,
            "reviewer": self.reviewer.pk,
            "submission_id": submission or uuid4(),
            "patient": self.other.pk,
        })

    def test_visit_notes_link_to_investigations(self):
        self.assertContains(self.client.get(reverse("visit_notes", args=[self.visit.pk])), self.url)

    def test_requests_allow_two_types_and_deliberate_repeats_but_not_replays(self):
        submission = uuid4()
        for kind, key in (("resting_ecg", submission), ("echo", None), ("resting_ecg", None), ("resting_ecg", submission)):
            self.assertRedirects(self.request_study(kind, submission=key), self.url)
        response = self.client.get(self.url)
        self.assertEqual([s.kind for s in response.context["investigations"].order_by("pk")], [
            "resting_ecg", "echo", "resting_ecg",
        ])
        for study in response.context["investigations"]:
            self.assertEqual(study.visit.patient_id, self.patient.pk)
            self.assertEqual(study.reviewer, self.reviewer)
            self.assertEqual(study.created_by, self.staff)
            self.assertEqual(study.history.get().history_user, self.staff)

    def test_archived_patient_can_view_but_not_request(self):
        self.patient.archive(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.request_study("resting_ecg").status_code, 409)
        self.assertFalse(self.client.get(self.url).context["investigations"].exists())

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(self.request_study("resting_ecg").status_code, 302)

    def test_performed_report_requires_evidence_and_preserves_attribution(self):
        self.request_study("resting_ecg")
        study = self.visit.investigations.get()
        url = f"{self.url}{study.pk}/update/"
        self.assertRedirects(self.client.post(url, {
            "action": "perform", "performed_at": "2026-05-01T12:30", "performer": self.reviewer.pk,
        }), self.url)
        self.assertEqual(self.client.post(url, {"action": "release", "report_reference": " "}).status_code, 400)
        study.refresh_from_db()
        self.assertEqual(study.status, "performed")
        self.assertEqual(study.performer, self.reviewer)
        self.assertRedirects(self.client.post(url, {"action": "release", "report_reference": "ECG-EXAMPLE-22"}), self.url)
        study.refresh_from_db()
        self.assertEqual(study.status, "report_available")
        self.assertEqual(study.history.first().history_user, self.staff)
        with self.assertRaises(ProtectedError):
            self.visit.delete()

    def test_visit_cancellation_does_not_cancel_study_and_study_needs_reason(self):
        self.request_study("echo")
        study = self.visit.investigations.get()
        self.visit.set_status(Visit.STATUS_CANCELLED, actor=self.staff)
        url = f"{self.url}{study.pk}/update/"
        self.assertEqual(self.client.post(url, {"action": "cancel"}).status_code, 400)
        study.refresh_from_db()
        self.assertEqual(study.status, "requested")
        self.assertRedirects(self.client.post(url, {"action": "cancel", "cancellation_reason": "Patient rescheduled"}), self.url)
        study.refresh_from_db()
        self.assertEqual(study.status, "cancelled")
        self.assertEqual(study.cancellation_reason, "Patient rescheduled")

    def test_request_form_still_works_after_a_refused_update(self):
        study, url = self.make_study()
        response = self.client.post(url, {"action": "perform", "performed_at": "2999-01-01T10:00"})
        self.assertContains(response, f'action="{self.url}"', status_code=400)

    def test_reused_submission_with_different_choices_is_reported_not_dropped(self):
        submission = uuid4()
        self.request_study("echo", submission=submission)
        response = self.request_study("holter", submission=submission)
        self.assertEqual(response.status_code, 409)
        fresh = response.context["form"]["submission_id"].value()
        self.assertNotEqual(str(fresh), str(submission))
        self.assertRedirects(self.request_study("holter", submission=fresh), self.url)
        self.assertEqual(self.visit.investigations.count(), 2)

    def test_replay_after_handover_is_still_a_replay(self):
        submission = uuid4()
        self.request_study("echo", submission=submission)
        study = self.visit.investigations.get()
        self.client.post(f"{self.url}{study.pk}/update/", {"action": "handover", "reviewer": self.orderer.pk})
        self.assertRedirects(self.request_study("echo", submission=submission), self.url)

    def make_study(self):
        self.request_study("echo")
        study = self.visit.investigations.get()
        return study, f"{self.url}{study.pk}/update/"

    def test_invalid_moves_and_future_exam_time_are_refused(self):
        study, url = self.make_study()
        release = {"action": "release", "report_reference": "ECHO-1"}
        self.assertEqual(self.client.post(url, release).status_code, 409)
        self.assertEqual(self.client.post(url, {"action": "perform", "performed_at": "2999-01-01T10:00"}).status_code, 400)
        self.assertEqual(self.client.post(url, {"action": "delete"}).status_code, 400)
        self.client.post(url, {"action": "cancel", "cancellation_reason": "Not needed"})
        perform = {"action": "perform", "performed_at": "2026-05-01T12:30"}
        self.assertEqual(self.client.post(url, perform).status_code, 409)
        study.refresh_from_db()
        self.assertEqual(study.status, "cancelled")

    def test_cancelling_a_performed_study_keeps_exam_details_and_history(self):
        study, url = self.make_study()
        self.client.post(url, {"action": "perform", "performed_at": "2026-05-01T12:30"})
        self.client.post(url, {"action": "cancel", "cancellation_reason": "Unreadable recording"})
        study.refresh_from_db()
        self.assertEqual(study.status, "cancelled")
        self.assertIsNotNone(study.performed_at)
        self.assertEqual(study.history.count(), 3)
        page = self.client.get(self.url)
        self.assertContains(page, "Unreadable recording")
        self.assertContains(page, "reception")

    def test_visit_with_a_study_cannot_change_patient_or_be_deleted(self):
        self.make_study()
        self.visit.patient = self.other
        with self.assertRaises(ValidationError):
            self.visit.full_clean()
        response = self.client.post(reverse("visit_delete", args=[self.visit.pk]), follow=True)
        self.assertContains(response, "investigation")
        self.assertTrue(Visit.objects.filter(pk=self.visit.pk).exists())

    def test_admin_cannot_add_change_or_delete_studies(self):
        model_admin = admin.site._registry[Investigation]
        for check in (model_admin.has_add_permission, model_admin.has_change_permission,
                      model_admin.has_delete_permission):
            self.assertFalse(check(None))

    def test_study_update_cannot_cross_visits_and_reassigns_to_doctor_without_login(self):
        self.request_study("echo")
        study = self.visit.investigations.get()
        another_visit = Visit.objects.create(patient=self.other, room=self.visit.room, start_time=self.visit.start_time)
        data = {"action": "handover", "reviewer": self.orderer.pk}
        self.assertEqual(self.client.post(f"/visit/{another_visit.pk}/investigations/{study.pk}/update/", data).status_code, 404)
        self.assertRedirects(self.client.post(f"{self.url}{study.pk}/update/", data), self.url)
        study.refresh_from_db()
        self.assertEqual(study.reviewer, self.orderer)
