from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from ..models import (
    Admission,
    Bed,
    Bill,
    ConsultationCode,
    Patient,
    Room,
    Visit,
)


class ListPaginationTest(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="pager")
        self.client.force_login(user)

        room = Room.objects.create(name="Pagination Exam", room_type="examination")
        ward = Room.objects.create(name="Pagination Ward", room_type="ward")
        bed = Bed.objects.create(label="P-1", room=ward)
        code = ConsultationCode.objects.create(
            code="PAGE-1", description="Pagination test", fixed_cost="50.00"
        )
        base_time = timezone.make_aware(datetime(2026, 1, 1, 8))

        for index in range(26):
            patient = Patient.objects.create(
                first_name="Pagination", last_name=f"Patient {index:02}"
            )
            visit = Visit.objects.create(
                patient=patient,
                room=room,
                start_time=base_time + timedelta(hours=index),
            )
            Admission.objects.create(
                patient=patient,
                bed=bed,
                admission_date=base_time + timedelta(days=index),
            )
            Bill.objects.create(
                patient=patient,
                visit=visit,
                consultation_code=code,
            )

    def test_all_target_lists_paginate_and_preserve_filters(self):
        cases = (
            ("/patients/", {"q": "Pagination"}, "?q=Pagination&amp;page=1"),
            (
                "/visits/",
                {"q": "Pagination", "status": Visit.STATUS_SCHEDULED},
                "?q=Pagination&amp;status=scheduled&amp;page=1",
            ),
            ("/admissions/", {"q": "Pagination"}, "?q=Pagination&amp;page=1"),
            (
                "/bills/",
                {"q": "Pagination", "status": Bill.STATUS_UNPAID},
                "?q=Pagination&amp;status=unpaid&amp;page=1",
            ),
        )

        for url, filters, expected_link in cases:
            with self.subTest(url=url):
                response = self.client.get(url, {**filters, "page": 2})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["paginator"].per_page, 25)
                self.assertEqual(response.context["paginator"].count, 26)
                self.assertEqual(len(response.context["page_obj"].object_list), 1)
                self.assertContains(response, expected_link)

    def test_visit_list_selects_related_patient_doctor_room_and_note(self):
        response = self.client.get("/visits/")
        select_related = response.context["paginator"].object_list.query.select_related

        self.assertEqual(set(select_related), {"patient", "doctor", "room", "note"})
