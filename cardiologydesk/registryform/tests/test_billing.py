from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from ..models import (
    Admission,
    Bed,
    Bill,
    ConsultationCode,
    Doctor,
    Encounter,
    InvoiceCounter,
    Patient,
    Room,
    Visit,
)


class BillModelTest(TestCase):
    def test_total_cost_adds_fixed_and_additional_costs(self):
        patient = Patient.objects.create(
            first_name="Bill", last_name="Patient", date_of_birth=None
        )
        code = ConsultationCode.objects.create(
            code="CONS-100", description="Consultation", fixed_cost="120.00"
        )
        room = Room.objects.create(name="Exam Bill 1", room_type="examination")
        visit = Visit.objects.create(
            patient=patient,
            start_time=datetime.fromisoformat("2026-04-07T09:00Z"),
            room=room,
        )
        bill = Bill.objects.create(
            patient=patient,
            visit=visit,
            consultation_code=code,
            additional_cost="15.50",
        )

        self.assertEqual(str(bill.total_cost), "135.50")
        calculated = Bill.objects.annotate(calculated_total=Bill.total_cost_expression()).get(pk=bill.pk)
        self.assertEqual(calculated.calculated_total, bill.total_cost)

    def test_bill_requires_exactly_one_encounter(self):
        patient = Patient.objects.create(
            first_name="Bill", last_name="Patient", date_of_birth=None
        )
        code = ConsultationCode.objects.create(
            code="CONS-200", description="Echo", fixed_cost="80.00"
        )
        room = Room.objects.create(name="Exam Bill 2", room_type="examination")
        visit = Visit.objects.create(
            patient=patient,
            start_time=datetime.fromisoformat("2026-04-07T09:00Z"),
            room=room,
        )
        ward = Room.objects.create(name="Ward Bill 1", room_type="ward")
        bed = Bed.objects.create(label="B-Bill-1", room=ward)
        admission = Admission.objects.create(
            patient=patient,
            bed=bed,
            admission_date=datetime.fromisoformat("2026-04-07T10:00Z"),
        )
        bill = Bill(
            patient=patient,
            visit=visit,
            admission=admission,
            consultation_code=code,
        )

        with self.assertRaises(ValidationError):
            bill.full_clean()


class BillingViewTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="billing", password="pass1234")
        self.patient = Patient.objects.create(
            first_name="Paula", last_name="Price", date_of_birth=None
        )
        self.other_patient = Patient.objects.create(
            first_name="Oscar", last_name="Other", date_of_birth=None
        )
        self.doctor = Doctor.objects.create(first_name="Nina", last_name="Hart")
        self.room = Room.objects.create(name="Exam Billing", room_type="examination")
        self.ward = Room.objects.create(name="Ward Billing", room_type="ward")
        self.bed = Bed.objects.create(label="WB-1", room=self.ward)
        self.visit = Visit.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            room=self.room,
            start_time=datetime.fromisoformat("2026-04-07T09:00Z"),
        )
        self.admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-07T12:00Z"),
        )
        self.consultation_code = ConsultationCode.objects.create(
            code="CONS-300",
            description="Follow-up",
            fixed_cost="200.00",
        )
        self.client.login(username="billing", password="pass1234")

    def test_bill_without_encounter_shows_one_plain_message(self):
        response = self.client.post("/bill/new/", {
            "patient": self.patient.pk, "consultation_code": self.consultation_code.pk,
            "additional_cost": "0", "currency": "RON",
        })
        errors = response.context["form"].non_field_errors()
        self.assertEqual(list(errors), ["Select either a visit or an admission for the bill."])
        self.assertNotContains(response, "bill_requires_single_encounter")

    def test_negative_additional_cost_is_rejected(self):
        response = self.client.post("/bill/new/", {
            "patient": self.patient.pk, "visit": self.visit.pk,
            "consultation_code": self.consultation_code.pk,
            "additional_cost": "-200", "currency": "RON",
        })
        self.assertIn("additional_cost", response.context["form"].errors)
        self.assertFalse(Bill.objects.exists())

    def test_bill_form_lists_encounters_of_the_submitted_patient(self):
        other_visit = Visit.objects.create(
            patient=self.other_patient, doctor=self.doctor, room=self.room,
            start_time=datetime.fromisoformat("2026-04-08T09:00Z"),
        )
        response = self.client.post("/bill/new/", {
            "patient": self.other_patient.pk, "consultation_code": self.consultation_code.pk,
            "additional_cost": "0",
        })
        self.assertEqual(list(response.context["form"].fields["visit"].queryset), [other_visit])
        # Choosing a patient on a new bill reloads the page for that patient.
        response = self.client.get("/bill/new/")
        self.assertContains(response, "data-reload-on-patient")
        self.assertContains(response, "js/bill-form.js")
        bill = Bill.objects.create(
            patient=self.patient, visit=self.visit, consultation_code=self.consultation_code
        )
        self.assertNotContains(self.client.get(f"/bill/edit/{bill.pk}/"), "data-reload-on-patient")

    def test_bill_list_requires_login(self):
        self.client.logout()
        response = self.client.get("/bills/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_bill_create_for_visit_redirects_with_message(self):
        response = self.client.post(
            "/bill/new/",
            {
                "patient": self.patient.pk,
                "visit": self.visit.pk,
                "consultation_code": self.consultation_code.pk,
                "additional_cost": "25.00",
            },
            follow=True,
        )

        self.assertRedirects(response, "/bills/")
        self.assertContains(response, "Bill saved successfully.")
        self.assertTrue(
            Bill.objects.filter(visit=self.visit, patient=self.patient).exists()
        )

    def test_bill_list_filters_by_patient(self):
        Bill.objects.create(
            patient=self.patient,
            visit=self.visit,
            consultation_code=self.consultation_code,
            additional_cost="25.00",
        )
        other_room = Room.objects.create(name="Exam Other", room_type="examination")
        other_visit = Visit.objects.create(
            patient=self.other_patient,
            room=other_room,
            start_time=datetime.fromisoformat("2026-04-08T09:00Z"),
        )
        Bill.objects.create(
            patient=self.other_patient,
            visit=other_visit,
            consultation_code=self.consultation_code,
            additional_cost="10.00",
        )

        response = self.client.get("/bills/", {"patient": self.patient.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Paula Price")
        self.assertNotContains(response, "Oscar Other")

    def test_patient_views_link_to_bills_and_show_patient_billing(self):
        bill = Bill.objects.create(
            patient=self.patient,
            admission=self.admission,
            consultation_code=self.consultation_code,
            additional_cost="50.00",
        )

        patient_list_response = self.client.get("/patients/")
        self.assertContains(patient_list_response, f"/patient/{self.patient.pk}/bills/")

        bills_tab_response = self.client.get(f"/patient/{self.patient.pk}/bills/")
        self.assertEqual(bills_tab_response.status_code, 200)
        self.assertContains(bills_tab_response, bill.consultation_code.code)
        self.assertContains(bills_tab_response, "250.00")
        self.assertContains(bills_tab_response, f"/bill/new/?patient={self.patient.pk}")

    def test_encounter_forms_link_to_filtered_bill_pages(self):
        visit_response = self.client.get(f"/visit/edit/{self.visit.pk}/")
        self.assertContains(visit_response, f"/bills/?visit={self.visit.pk}")
        self.assertContains(visit_response, f"/bill/new/?visit={self.visit.pk}")

        admission_response = self.client.get(f"/admission/edit/{self.admission.pk}/")
        self.assertContains(
            admission_response, f"/bills/?admission={self.admission.pk}"
        )
        self.assertContains(
            admission_response, f"/bill/new/?admission={self.admission.pk}"
        )


class BillPaymentTests(TestCase):
    """Payment status, invoice numbers and the paid-bill report (#68)."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cashier", password="pass1234"
        )
        self.patient = Patient.objects.create(first_name="Petra", last_name="Pay")
        self.doc_a = Doctor.objects.create(first_name="Ana", last_name="Alpha")
        self.doc_b = Doctor.objects.create(first_name="Bob", last_name="Beta")
        self.room = Room.objects.create(name="Exam Pay", room_type="examination")
        self.ward = Room.objects.create(name="Ward Pay", room_type="ward")
        self.bed = Bed.objects.create(label="WP-1", room=self.ward)
        self.code = ConsultationCode.objects.create(
            code="PAY-1", description="Consult", fixed_cost="100.00"
        )
        self.client.login(username="cashier", password="pass1234")

    def _visit(self, doctor, hour):
        return Visit.objects.create(
            patient=self.patient,
            doctor=doctor,
            room=self.room,
            start_time=datetime.fromisoformat(f"2026-04-07T{hour:02d}:00Z"),
        )

    def _bill(self, doctor=None, extra="0.00", hour=8, **kwargs):
        return Bill.objects.create(
            patient=self.patient,
            visit=self._visit(doctor or self.doc_a, hour),
            consultation_code=self.code,
            additional_cost=extra,
            **kwargs,
        )

    # --- model ---------------------------------------------------------

    def test_new_bill_is_unpaid_with_sequential_invoice_number(self):
        first = self._bill(hour=8)
        second = self._bill(hour=9)
        self.assertEqual(first.status, Bill.STATUS_UNPAID)
        self.assertEqual(second.invoice_number, first.invoice_number + 1)
        self.assertEqual(first.currency, "RON")
        self.assertEqual(first.invoice_label, f"INV-{first.invoice_number:06d}")

    def test_invoice_numbers_are_never_reused_after_delete(self):
        first = self._bill(hour=8)
        last_number = first.invoice_number
        first.delete()
        second = self._bill(hour=9)
        self.assertGreater(second.invoice_number, last_number)
        self.assertEqual(InvoiceCounter.objects.get().last_value, second.invoice_number)

    def test_cancelled_bill_keeps_its_number(self):
        bill = self._bill()
        number = bill.invoice_number
        bill.cancel()
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)
        self.assertEqual(bill.invoice_number, number)

    def test_cancelled_bill_rejects_payment_and_repeat_cancellation(self):
        bill = self._bill()
        bill.cancel()
        with self.assertRaises(ValidationError):
            bill.mark_paid(Bill.PAYMENT_CARD)
        with self.assertRaises(ValidationError):
            bill.cancel()
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)
        self.assertIsNone(bill.paid_at)

    def test_mark_paid_sets_payment_details(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CARD)
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        self.assertEqual(bill.payment_method, Bill.PAYMENT_CARD)
        self.assertIsNotNone(bill.paid_at)

    def test_mark_paid_rejects_invalid_method(self):
        bill = self._bill()
        with self.assertRaises(ValidationError):
            bill.mark_paid("bitcoin")

    def test_paid_bill_cannot_be_edited(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        bill.additional_cost = "50.00"
        with self.assertRaises(ValidationError):
            bill.save()
        bill.refresh_from_db()
        self.assertEqual(str(bill.additional_cost), "0.00")

    def test_paid_bill_cannot_go_back_to_unpaid(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        bill.status = Bill.STATUS_UNPAID
        with self.assertRaises(ValidationError):
            bill.save()

    def test_paid_bill_can_be_cancelled(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        bill.cancel()
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)

    def test_cancelled_bill_is_final(self):
        bill = self._bill()
        bill.cancel()
        bill.status = Bill.STATUS_UNPAID
        with self.assertRaises(ValidationError):
            bill.save()

    def test_unpaid_bill_can_still_be_edited(self):
        bill = self._bill()
        bill.additional_cost = "5.00"
        bill.save()
        bill.refresh_from_db()
        self.assertEqual(str(bill.additional_cost), "5.00")

    def test_full_clean_rejects_paid_without_method(self):
        bill = self._bill()
        bill.status = Bill.STATUS_PAID
        with self.assertRaises(ValidationError):
            bill.full_clean()

    def test_status_change_recorded_in_history(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        statuses = list(bill.history.order_by("history_id").values_list("status", flat=True))
        self.assertEqual(statuses, [Bill.STATUS_UNPAID, Bill.STATUS_PAID])

    # --- views ---------------------------------------------------------

    def test_edit_view_redirects_for_paid_bill(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.post(
            f"/bill/edit/{bill.pk}/",
            {
                "patient": self.patient.pk,
                "visit": bill.visit_id,
                "consultation_code": self.code.pk,
                "additional_cost": "99.00",
            },
            follow=True,
        )
        self.assertRedirects(response, "/bills/")
        self.assertContains(response, "Only unpaid bills can be changed.")
        bill.refresh_from_db()
        self.assertEqual(str(bill.additional_cost), "0.00")

    def test_delete_view_refuses_paid_bill(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        self.client.post(f"/bill/delete/{bill.pk}/")
        self.assertTrue(Bill.objects.filter(pk=bill.pk).exists())

    def test_pay_view_marks_bill_paid(self):
        bill = self._bill()
        response = self.client.post(
            f"/bill/pay/{bill.pk}/", {"payment_method": "transfer"}, follow=True
        )
        self.assertRedirects(response, "/bills/")
        self.assertContains(response, "Bill marked as paid.")
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        self.assertEqual(bill.payment_method, "transfer")

    def test_pay_view_requires_method(self):
        bill = self._bill()
        response = self.client.post(f"/bill/pay/{bill.pk}/", {"payment_method": ""})
        self.assertEqual(response.status_code, 200)
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_UNPAID)

    def test_cancel_view_cancels_paid_bill(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get(f"/bill/cancel/{bill.pk}/")
        self.assertContains(response, bill.invoice_label)
        self.client.post(f"/bill/cancel/{bill.pk}/")
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_CANCELLED)

    def test_payment_views_require_login(self):
        bill = self._bill()
        self.client.logout()
        for url in (
            f"/bill/pay/{bill.pk}/",
            f"/bill/cancel/{bill.pk}/",
            "/bills/report/",
        ):
            response = self.client.post(url, {"payment_method": "cash"})
            self.assertEqual(response.status_code, 302, url)
            self.assertIn("/accounts/login/", response["Location"])
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_UNPAID)

    def test_bill_list_filters_by_status_and_highlights_unpaid(self):
        unpaid = self._bill(hour=8)
        paid = self._bill(hour=9)
        paid.mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get("/bills/?status=unpaid")
        self.assertEqual(list(response.context["bills"]), [unpaid])
        self.assertContains(response, 'class="table-warning"')

    def test_patient_page_shows_unpaid_balance(self):
        self._bill(extra="20.00", hour=8)
        paid = self._bill(hour=9)
        paid.mark_paid(Bill.PAYMENT_CASH)
        for url in (f"/patient/{self.patient.pk}/", f"/patient/{self.patient.pk}/bills/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(
                    response.context["unpaid_totals"],
                    [{"currency": "RON", "total": Decimal("120.00"), "count": 1}],
                )
                self.assertContains(response, "Unpaid balance:")

    # --- report --------------------------------------------------------

    def test_report_matches_sum_of_paid_bills(self):
        day = timezone.make_aware(datetime(2026, 4, 7, 12, 0))
        other_day = day + timedelta(days=1)
        paid_specs = [
            (self.doc_a, "10.00", Bill.PAYMENT_CASH, day),
            (self.doc_a, "0.00", Bill.PAYMENT_CARD, day),
            (self.doc_b, "35.50", Bill.PAYMENT_CASH, day),
        ]
        expected = Decimal("0")
        for hour, (doctor, extra, method, when) in enumerate(paid_specs, start=8):
            bill = self._bill(doctor=doctor, extra=extra, hour=hour)
            bill.mark_paid(method, paid_at=when)
            expected += bill.total_cost
        # Excluded: unpaid, cancelled after payment, paid on another day.
        self._bill(hour=12)
        cancelled = self._bill(hour=13)
        cancelled.mark_paid(Bill.PAYMENT_CASH, paid_at=day)
        cancelled.cancel()
        self._bill(hour=14).mark_paid(Bill.PAYMENT_CASH, paid_at=other_day)

        response = self.client.get("/bills/report/?period=day&date=2026-04-07")
        ctx = response.context
        self.assertEqual(
            [(t["currency"], t["total"], t["count"]) for t in ctx["totals"]],
            [("RON", expected, 3)],
        )
        by_method = {r["payment_method"]: r["total"] for r in ctx["by_method"]}
        self.assertEqual(by_method, {"cash": Decimal("245.50"), "card": Decimal("100.00")})
        by_doctor = {r["doctor"].last_name: r["total"] for r in ctx["by_doctor"]}
        self.assertEqual(by_doctor, {"Alpha": Decimal("210.00"), "Beta": Decimal("135.50")})
        self.assertEqual(sum(by_method.values()), expected)
        self.assertEqual(sum(by_doctor.values()), expected)

    def test_monthly_report_covers_whole_month(self):
        early = timezone.make_aware(datetime(2026, 4, 1, 0, 30))
        late = timezone.make_aware(datetime(2026, 4, 30, 23, 30))
        self._bill(hour=8).mark_paid(Bill.PAYMENT_CASH, paid_at=early)
        self._bill(hour=9).mark_paid(Bill.PAYMENT_CASH, paid_at=late)
        self._bill(hour=10).mark_paid(
            Bill.PAYMENT_CASH, paid_at=late + timedelta(hours=1)
        )
        response = self.client.get("/bills/report/?period=month&date=2026-04-15")
        self.assertEqual(response.context["totals"][0]["count"], 2)

    def test_report_groups_admission_bills_by_admission_doctor(self):
        admission = Admission.objects.create(
            patient=self.patient,
            doctor=self.doc_b,
            bed=self.bed,
            admission_date=datetime.fromisoformat("2026-04-07T12:00Z"),
        )
        bill = Bill.objects.create(
            patient=self.patient, admission=admission, consultation_code=self.code
        )
        when = timezone.make_aware(datetime(2026, 4, 7, 15, 0))
        bill.mark_paid(Bill.PAYMENT_INSURANCE, paid_at=when)
        response = self.client.get("/bills/report/?period=day&date=2026-04-07")
        self.assertEqual(
            [r["doctor"] for r in response.context["by_doctor"]], [self.doc_b]
        )

    def test_report_defaults_to_today(self):
        self._bill().mark_paid(Bill.PAYMENT_CASH)
        response = self.client.get("/bills/report/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["totals"][0]["count"], 1)


    def test_admin_locks_paid_bills(self):
        admin_user = get_user_model().objects.create_superuser(
            "billadmin", "billadmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        url = f"/admin/registryform/bill/{bill.pk}/change/"
        response = self.client.get(url)
        self.assertNotContains(response, 'name="additional_cost"')
        self.assertContains(response, 'name="status"')
        response = self.client.post(url, {"status": "unpaid"})
        self.assertEqual(response.status_code, 200)  # re-rendered with error
        bill.refresh_from_db()
        self.assertEqual(bill.status, Bill.STATUS_PAID)
        response = self.client.get(f"/admin/registryform/bill/{bill.pk}/delete/")
        self.assertEqual(response.status_code, 403)

    # --- deletion protection ------------------------------------------

    def test_deleting_visit_with_paid_bill_is_refused(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        with self.assertRaises(ProtectedError):
            bill.visit.delete()
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())
        self.assertTrue(Bill.objects.filter(pk=bill.pk).exists())

    def test_deleting_visit_with_cancelled_bill_is_refused(self):
        bill = self._bill()
        bill.cancel()
        with self.assertRaises(ProtectedError):
            bill.visit.delete()

    def test_deleting_visit_with_only_unpaid_bills_cascades(self):
        bill = self._bill()
        bill.visit.delete()
        self.assertFalse(Bill.objects.filter(pk=bill.pk).exists())

    def test_deleting_patient_with_paid_bill_is_refused(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CARD)
        with self.assertRaises(ProtectedError):
            self.patient.delete()
        # Nothing was deleted: the whole cascade is rolled back.
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())
        self.assertTrue(Encounter.objects.filter(visit_id=bill.visit_id).exists())

    def test_deleting_admission_with_paid_bill_is_refused(self):
        admission = Admission.objects.create(
            patient=self.patient, bed=self.bed, admission_date=datetime.fromisoformat("2026-04-07T12:00Z")
        )
        Bill.objects.create(
            patient=self.patient, admission=admission, consultation_code=self.code
        ).mark_paid(Bill.PAYMENT_INSURANCE)
        with self.assertRaises(ProtectedError):
            admission.delete()

    def test_paid_bill_cannot_be_deleted_directly(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        with self.assertRaises(ProtectedError):
            bill.delete()

    def test_visit_delete_view_explains_and_refuses(self):
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        url = f"/visit/delete/{bill.visit_id}/"
        response = self.client.get(url)
        self.assertContains(response, bill.invoice_label)
        self.assertContains(response, "cannot be deleted")
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Cannot delete this record")
        self.assertNotContains(response, "Visit deleted successfully.")
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())

    def test_visit_delete_view_still_works_with_unpaid_bill(self):
        bill = self._bill()
        response = self.client.post(f"/visit/delete/{bill.visit_id}/", follow=True)
        self.assertContains(response, "Visit deleted successfully.")
        self.assertFalse(Bill.objects.filter(pk=bill.pk).exists())

    def test_admin_shows_paid_bills_as_protected_on_visit_delete(self):
        admin_user = get_user_model().objects.create_superuser(
            "visitadmin", "visitadmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        bill = self._bill()
        bill.mark_paid(Bill.PAYMENT_CASH)
        url = f"/admin/registryform/visit/{bill.visit_id}/delete/"
        response = self.client.get(url)
        self.assertContains(response, "Cannot delete visit")
        self.client.post(url, {"post": "yes"})
        self.assertTrue(Visit.objects.filter(pk=bill.visit_id).exists())

    def test_admin_bulk_delete_refuses_selection_with_paid_bills(self):
        admin_user = get_user_model().objects.create_superuser(
            "bulkadmin", "bulkadmin@example.com", "pass1234"
        )
        self.client.force_login(admin_user)
        unpaid = self._bill(hour=8)
        paid = self._bill(hour=9)
        paid.mark_paid(Bill.PAYMENT_CASH)
        self.client.post(
            "/admin/registryform/bill/",
            {
                "action": "delete_selected",
                "_selected_action": [unpaid.pk, paid.pk],
                "post": "yes",
            },
        )
        # The whole action is refused; nothing is deleted.
        self.assertTrue(Bill.objects.filter(pk=unpaid.pk).exists())
        self.assertTrue(Bill.objects.filter(pk=paid.pk).exists())


class BillListAndPickerTest(TestCase):
    """Bills: newest first, a from/to date filter (review item 10) and the
    same type-to-search patient picker as the other forms (item 12)."""

    def setUp(self):
        user = get_user_model().objects.create_user(username="cashier", password="pass1234")
        self.client.force_login(user)
        self.patient = Patient.objects.create(first_name="Bill", last_name="Picker")
        room = Room.objects.create(name="Cabinet B", room_type="examination")
        self.code = ConsultationCode.objects.create(
            code="CONS-B", description="Consultation", fixed_cost=Decimal("100.00")
        )
        self.bills = []
        for day in (1, 10, 20):
            visit = Visit.objects.create(
                patient=self.patient,
                room=room,
                start_time=datetime.fromisoformat(f"2026-03-{day:02d}T10:00+02:00"),
                duration=30,
            )
            bill = Bill.objects.create(
                patient=self.patient,
                visit=visit,
                consultation_code=self.code,
                created_at=datetime.fromisoformat(f"2026-03-{day:02d}T11:00+02:00"),
            )
            self.bills.append(bill)

    def test_newest_first(self):
        response = self.client.get("/bills/")
        self.assertEqual(list(response.context["bills"]), self.bills[::-1])

    def test_date_range(self):
        response = self.client.get("/bills/", {"from": "2026-03-05", "to": "2026-03-10"})
        self.assertEqual(list(response.context["bills"]), [self.bills[1]])

    def test_new_bill_uses_the_search_picker(self):
        response = self.client.get("/bill/new/")
        self.assertContains(response, 'id="patient-search"')
        self.assertContains(response, '<input type="hidden" name="patient"')
        self.assertContains(response, f'value="{self.patient.pk} - Bill Picker"')

    def test_typed_name_without_a_choice_asks_to_pick_one(self):
        response = self.client.post(
            "/bill/new/", {"patient": "", "consultation_code": self.code.pk}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a patient from the suggestions.")
