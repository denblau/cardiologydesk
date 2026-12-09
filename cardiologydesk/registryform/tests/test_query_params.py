
from django.contrib.auth import get_user_model
from django.test import TestCase

from ..models import (
    Patient,
)


class MalformedQueryParamTests(TestCase):
    """Malformed IDs and dates in the query string are ignored, never a 500 (#93)."""

    BAD_VALUES = ["abc", "1x", "-1", "0", "1.5", "²", "9" * 30]
    ID_PARAMS = ["patient", "visit", "admission", "plan", "doctor", "room", "bed", "duration"]

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="staff", password="pw")
        self.client.force_login(self.user)

    def test_issue_urls_ignore_bad_values(self):
        for url in (
            "/bills/?patient=abc",
            "/bills/?visit=1x",
            "/bills/?admission=1x",
            "/bill/new/?patient=abc",
            "/bill/new/?visit=abc",
            "/bill/new/?admission=abc",
            "/measurement/new/?patient=abc",
            "/medication-entry/new/?plan=abc",
            "/visits/today/?date=2026-02-30",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_every_registry_url_survives_bad_query_values(self):
        from django.urls import reverse

        from .. import urls as registry_urls

        for pattern in registry_urls.urlpatterns:
            kwargs = {name: 999999 for name in pattern.pattern.converters}
            url = reverse(pattern.name, kwargs=kwargs)
            for value in self.BAD_VALUES:
                query = {name: value for name in self.ID_PARAMS}
                query["date"] = "2026-02-30"
                with self.subTest(url=url, value=value):
                    response = self.client.get(url, query)
                    self.assertLess(response.status_code, 500)

    def test_parse_positive_int(self):
        from ..views.params import _parse_positive_int

        self.assertEqual(_parse_positive_int("42"), 42)
        self.assertEqual(_parse_positive_int(" 7 "), 7)
        self.assertEqual(_parse_positive_int(str(2**63 - 1)), 2**63 - 1)
        for value in [None, "", *self.BAD_VALUES, str(2**63)]:
            with self.subTest(value=value):
                self.assertIsNone(_parse_positive_int(value))

    def test_valid_patient_filter_still_applies(self):
        patient = Patient.objects.create(first_name="Ana", last_name="Pop")
        response = self.client.get("/measurement/new/", {"patient": patient.pk})
        self.assertEqual(response.context["patient"], patient)

    def test_create_initial_values_are_parsed(self):
        visit = self.client.get("/visit/new/", {
            "patient": "42", "room": "7", "doctor": "3", "duration": "45",
            "start_time": "2026-06-01T10:00",
        }).context["form"].initial
        self.assertEqual((visit["patient"], visit["room"], visit["doctor"], visit["duration"]), (42, 7, 3, 45))
        self.assertEqual(visit["start_time"].hour, 10)

        admission = self.client.get("/admission/new/", {
            "patient": "42", "bed": "7", "doctor": "3", "duration": "15",
            "admission_date": "2026-06-01T10:00",
        }).context["form"].initial
        self.assertEqual((admission["patient"], admission["bed"], admission["doctor"], admission["duration"]), (42, 7, 3, 15))
        self.assertEqual(admission["admission_date"].hour, 10)
