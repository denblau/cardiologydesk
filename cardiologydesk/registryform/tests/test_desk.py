from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import formats, timezone, translation

from ..models import (
    Admission,
    AuditLog,
    Bed,
    Bill,
    ConsultationCode,
    Doctor,
    Patient,
    Room,
    Visit,
)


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
        self.doctor = Doctor.objects.create(first_name="Dora", last_name="Desk", user=self.doctor_user)
        self.other_doctor = Doctor.objects.create(first_name="Otto", last_name="Other")
        self.room = Room.objects.create(name="Exam 46", room_type="examination")
        self.room2 = Room.objects.create(name="Exam 47", room_type="examination")
        self.ward = Room.objects.create(name="Ward 46", room_type="ward")
        self.beds = [Bed.objects.create(label=f"W46-{i}", room=self.ward) for i in range(3)]
        self.code = ConsultationCode.objects.create(code="D46", description="x", fixed_cost="100.00")
        self.slot = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
        self.client.login(username="desk46", password="pass1234")

    def _patient(self, name="Pat"):
        return Patient.objects.create(first_name=name, last_name="Desk")

    def _visit(self, hour=9, doctor=None, room=None, status=None):
        visit = Visit.objects.create(
            patient=self._patient(f"V{hour}"),
            doctor=doctor or self.doctor,
            room=room or self.room,
            start_time=self.slot.replace(hour=hour),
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
            Bill.objects.create(patient=visit.patient, visit=visit, consultation_code=self.code)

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
        self.assertEqual([v.patient.first_name for v in ctx["today_visits"]], ["V10", "V12"])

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
            Bill.objects.create(patient=v.patient, visit=v, consultation_code=self.code, additional_cost="5.00")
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
            first_name="Enc", last_name="Check", medical_history="SECRET-HISTORY"
        )
        Visit.objects.create(
            patient=patient, doctor=self.doctor, room=self.room,
            start_time=self.slot, duration=30, details="SECRET-DETAILS",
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


class ReviewPagesTest(TestCase):
    """Desk activity names, the home redirect, date formats and About text
    (review items 16-19)."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="deskuser", password="pass1234")

    def test_recent_activity_names_the_patient(self):
        self.client.force_login(self.user)
        patient = Patient.objects.create(first_name="Named", last_name="Patient")
        Visit.objects.create(
            patient=patient,
            room=Room.objects.create(name="Cabinet D", room_type="examination"),
            start_time=timezone.now() + timedelta(days=1),
            duration=30,
        )
        response = self.client.get("/desk/")
        self.assertContains(response, "Named Patient")
        names = {item["patient_name"] for item in response.context["recent_activity"]}
        self.assertEqual(names, {"Named Patient"})

    def test_home_sends_signed_in_staff_to_the_desk(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get("/"), "/desk/", fetch_redirect_response=False)

    def test_home_is_public_for_visitors(self):
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_english_dates_use_24_hours_and_iso_short_dates(self):
        moment = timezone.make_aware(datetime(2026, 12, 16, 14, 5))
        with translation.override("en"):
            self.assertEqual(formats.date_format(moment, "SHORT_DATETIME_FORMAT"), "2026-12-16 14:05")
            self.assertEqual(formats.date_format(moment, "DATETIME_FORMAT"), "16 Dec 2026, 14:05")
            self.assertEqual(formats.get_format("FIRST_DAY_OF_WEEK"), 1)

    def test_about_page_makes_no_hipaa_or_role_claims(self):
        response = self.client.get("/about/")
        for claim in ("HIPAA", "tamper-proof", "Role-based"):
            self.assertNotContains(response, claim)
