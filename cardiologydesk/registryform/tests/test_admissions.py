from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ..forms import AdmissionForm
from ..models import (
    Admission,
    Bed,
    Doctor,
    Patient,
    Room,
)


class AdmissionModelTest(TestCase):
    def test_admission_str(self):
        patient = Patient.objects.create(
            first_name="Zoe", last_name="Adams", date_of_birth=None
        )
        doctor = Doctor.objects.create(first_name="Amy", last_name="Tan")
        room = Room.objects.create(name="Ward C", room_type="ward")
        bed = Bed.objects.create(label="C-1", room=room)
        admission = Admission.objects.create(
            patient=patient,
            doctor=doctor,
            bed=bed,
            admission_date=datetime.fromisoformat("2026-04-01T08:00Z"),
            reason="Observation",
        )
        self.assertIn("Zoe", str(admission))
        self.assertIn("Adams", str(admission))

    def test_admission_discharge_and_duration_auto_computed(self):
        patient = Patient.objects.create(
            first_name="Eve", last_name="King", date_of_birth=None
        )
        ward = Room.objects.create(name="Ward E", room_type="ward")
        bed = Bed.objects.create(label="E-1", room=ward)
        admission = Admission.objects.create(
            patient=patient,
            bed=bed,
            admission_date=datetime.fromisoformat("2026-04-02T09:00Z"),
        )
        self.assertEqual(admission.duration, 12)
        self.assertIsNotNone(admission.discharge_date)


class AdmissionFormTest(TestCase):
    def test_admission_form_uses_expected_fields(self):
        form = AdmissionForm()
        self.assertEqual(
            list(form.fields.keys()),
            [
                "patient",
                "doctor",
                "bed",
                "admission_date",
                "duration",
                "discharge_date",
                "reason",
                "notes",
            ],
        )

    def test_admission_form_bed_queryset_includes_ward_beds(self):
        ward = Room.objects.create(name="Ward X", room_type="ward")
        bed = Bed.objects.create(label="X-1", room=ward)
        form = AdmissionForm()
        self.assertIn(bed, form.fields["bed"].queryset)


class AdmissionViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="ward_nurse", password="pass1234")
        self.client.login(username="ward_nurse", password="pass1234")
        self.patient = Patient.objects.create(
            first_name="Mark", last_name="West", date_of_birth=None
        )
        self.doctor = Doctor.objects.create(first_name="Lisa", last_name="Park")
        self.ward = Room.objects.create(name="Ward D", room_type="ward")
        self.bed = Bed.objects.create(label="D-1", room=self.ward)

    def test_admission_list_requires_login(self):
        self.client.logout()
        response = self.client.get("/admissions/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_admission_list_renders(self):
        Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-05T10:00Z"),
            reason="Chest pain",
        )
        response = self.client.get("/admissions/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark")

    def test_admission_create_redirects_with_message(self):
        response = self.client.post(
            "/admission/new/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-04-05T10:00",
                "reason": "Post-op monitoring",
            },
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        self.assertContains(response, "Admission saved successfully.")

    def test_admission_edit_redirects_with_message(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-05T10:00Z"),
            reason="Initial",
        )
        response = self.client.post(
            f"/admission/edit/{admission.pk}/",
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "bed": self.bed.pk,
                "admission_date": "2026-04-05T10:00",
                "reason": "Updated reason",
            },
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        self.assertContains(response, "Admission saved successfully.")

    def test_admission_edit_form_prefills_datetime_fields(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-05T10:00+03:00"),
            discharge_date=datetime.fromisoformat("2026-04-06T12:30+03:00"),
            reason="Initial",
        )
        response = self.client.get(f"/admission/edit/{admission.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-04-05T10:00"')
        self.assertContains(response, 'value="2026-04-06T12:30"')

    def test_admission_delete_redirects_with_message(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-05T10:00Z"),
            reason="Delete me",
        )
        response = self.client.post(
            f"/admission/delete/{admission.pk}/",
            follow=True,
        )
        self.assertRedirects(response, "/admissions/")
        self.assertContains(response, "Admission deleted successfully.")
        self.assertFalse(Admission.objects.filter(pk=admission.pk).exists())

    def test_admission_search_by_patient_name(self):
        other_patient = Patient.objects.create(
            first_name="Nora", last_name="East", date_of_birth=None
        )
        Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-05T10:00Z"),
            reason="A",
        )
        Admission.objects.create(
            patient=other_patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-06T10:00Z"),
            reason="B",
        )
        response = self.client.get("/admissions/", {"q": "Mark"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark")
        self.assertNotContains(response, "Nora")

    def test_delete_button_present_on_admission_edit(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-05T10:00Z"),
            reason="Check",
        )
        response = self.client.get(f"/admission/edit/{admission.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"/admission/delete/{admission.pk}/")


class AdmissionDischargeAndPeriodTest(TestCase):
    """Discharging from the list (review item 15) and the period filter (item 10)."""

    def setUp(self):
        user = get_user_model().objects.create_user(username="ward", password="pass1234")
        self.client.force_login(user)
        ward = Room.objects.create(name="Ward E", room_type="ward")
        now = timezone.now()

        def admit(name, bed_label, start, hours):
            return Admission.objects.create(
                patient=Patient.objects.create(first_name=name, last_name="Ward"),
                bed=Bed.objects.create(label=bed_label, room=ward),
                admission_date=start,
                duration=hours,
                reason="Observation",
            )

        self.past = admit("Past", "E-1", now - timedelta(days=5), 24)
        self.current = admit("Current", "E-2", now - timedelta(hours=2), 48)
        self.upcoming = admit("Upcoming", "E-3", now + timedelta(days=2), 24)

    def _discharge(self, admission, next_url="/admissions/"):
        return self.client.post(
            reverse("admission_discharge", args=[admission.pk]), {"next": next_url}
        )

    def test_discharge_ends_the_stay_now(self):
        response = self._discharge(self.current)
        self.assertRedirects(response, "/admissions/", fetch_redirect_response=False)
        self.current.refresh_from_db()
        self.assertLessEqual(self.current.discharge_date, timezone.now())
        self.assertGreater(self.current.discharge_date, self.current.admission_date)
        self.assertEqual(self.current.encounter.end_time, self.current.discharge_date)
        self.assertFalse(self.current.is_current)

    def test_only_a_current_stay_can_be_discharged(self):
        planned_end = self.upcoming.discharge_date
        response = self._discharge(self.upcoming)
        self.upcoming.refresh_from_db()
        self.assertEqual(self.upcoming.discharge_date, planned_end)
        messages = [str(m) for m in response.wsgi_request._messages]
        self.assertIn("Only a patient who is in the ward now can be discharged.", messages)

    def test_discharge_is_post_only(self):
        response = self.client.get(reverse("admission_discharge", args=[self.current.pk]))
        self.assertEqual(response.status_code, 405)

    def test_discharge_ignores_an_outside_next_url(self):
        response = self._discharge(self.current, next_url="https://example.com/")
        self.assertRedirects(response, "/admissions/", fetch_redirect_response=False)

    def test_discharge_button_only_for_current_stays(self):
        response = self.client.get("/admissions/")
        self.assertContains(response, reverse("admission_discharge", args=[self.current.pk]))
        self.assertNotContains(response, reverse("admission_discharge", args=[self.upcoming.pk]))
        self.assertNotContains(response, reverse("admission_discharge", args=[self.past.pk]))

    def test_list_is_newest_first(self):
        response = self.client.get("/admissions/")
        self.assertEqual(
            list(response.context["admissions"]), [self.upcoming, self.current, self.past]
        )

    def test_period_filter(self):
        for period, expected in [
            ("current", [self.current]),
            ("upcoming", [self.upcoming]),
            ("past", [self.past]),
            ("bogus", [self.upcoming, self.current, self.past]),
        ]:
            with self.subTest(period=period):
                response = self.client.get("/admissions/", {"period": period})
                self.assertEqual(list(response.context["admissions"]), expected)

    def test_reason_is_optional(self):
        self.assertFalse(AdmissionForm().fields["reason"].required)
