from datetime import datetime, time, timedelta

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    Sum,
)
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    TemplateView,
    UpdateView,
)

from ..forms import (
    BillForm,
    BillPaymentForm,
    BillReportForm,
)
from ..models import (
    Admission,
    Bill,
    Doctor,
    Patient,
    Visit,
)
from .mixins import CreatedByMixin, SearchableListMixin
from .params import _query_id


class BillListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Bill
    template_name = "registryform/list_bills.html"
    context_object_name = "bills"
    paginate_by = 25
    ordering = ("pk",)
    search_fields = ["patient__first_name", "patient__last_name", "consultation_code__code"]

    def get_queryset(self):
        qs = super().get_queryset().select_related("patient", "visit", "admission", "consultation_code")
        patient_id = _query_id(self.request, "patient")
        visit_id = _query_id(self.request, "visit")
        admission_id = _query_id(self.request, "admission")
        status = self.request.GET.get("status", "").strip()

        if patient_id:
            qs = qs.filter(patient_id=patient_id)

        if status in dict(Bill.STATUS_CHOICES):
            qs = qs.filter(status=status)

        if visit_id:
            qs = qs.filter(visit_id=visit_id)

        if admission_id:
            qs = qs.filter(admission_id=admission_id)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient_id = _query_id(self.request, "patient")
        visit_id = _query_id(self.request, "visit")
        admission_id = _query_id(self.request, "admission")
        context["selected_patient"] = (
            Patient.objects.filter(pk=patient_id).first() if patient_id else None
        )
        context["selected_visit"] = (
            Visit.objects.select_related("patient").filter(pk=visit_id).first()
            if visit_id
            else None
        )
        context["selected_admission"] = (
            Admission.objects.select_related("patient").filter(pk=admission_id).first()
            if admission_id
            else None
        )
        context["status_choices"] = Bill.STATUS_CHOICES
        context["selected_status"] = self.request.GET.get("status", "")
        return context


class BillCreateView(LoginRequiredMixin, CreatedByMixin, SuccessMessageMixin, CreateView):
    model = Bill
    form_class = BillForm
    template_name = "registryform/bill_form.html"
    success_url = "/bills"
    success_message = _("Bill saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient_id = _query_id(self.request, "patient")
        visit_id = _query_id(self.request, "visit")
        admission_id = _query_id(self.request, "admission")

        if visit_id:
            visit = Visit.objects.filter(pk=visit_id).first()
            if visit:
                initial["visit"] = visit.pk
                initial["patient"] = visit.patient_id

        if admission_id:
            admission = Admission.objects.filter(pk=admission_id).first()
            if admission:
                initial["admission"] = admission.pk
                initial["patient"] = admission.patient_id

        if patient_id and "patient" not in initial:
            patient = Patient.objects.filter(pk=patient_id).first()
            if patient:
                initial["patient"] = patient.pk

        return initial


class UnpaidBillRequiredMixin:
    """Redirect with an error if the bill is no longer unpaid.

    Paid bills can only be cancelled and cancelled bills are final (#68).
    Place after LoginRequiredMixin so anonymous users are redirected to login.
    """

    def dispatch(self, request, *args, **kwargs):
        bill = get_object_or_404(Bill, pk=kwargs["pk"])
        if not bill.is_editable:
            messages.error(
                request,
                _("Only unpaid bills can be changed. Cancel the bill instead."),
            )
            return redirect("bill_list")
        return super().dispatch(request, *args, **kwargs)


class BillEditView(
    LoginRequiredMixin, UnpaidBillRequiredMixin, SuccessMessageMixin, UpdateView
):
    model = Bill
    form_class = BillForm
    template_name = "registryform/bill_form.html"
    success_url = "/bills"
    success_message = _("Bill saved successfully.")


class BillDeleteView(LoginRequiredMixin, UnpaidBillRequiredMixin, DeleteView):
    model = Bill
    template_name = "registryform/confirm_delete.html"
    success_url = "/bills"

    def form_valid(self, form):
        messages.success(self.request, _("Bill deleted successfully."))
        return super().form_valid(form)


class BillPayView(
    LoginRequiredMixin, UnpaidBillRequiredMixin, SuccessMessageMixin, UpdateView
):
    model = Bill
    form_class = BillPaymentForm
    template_name = "registryform/bill_pay.html"
    success_url = "/bills"
    success_message = _("Bill marked as paid.")

    def form_valid(self, form):
        self.object.mark_paid(form.cleaned_data["payment_method"])
        messages.success(self.request, self.success_message)
        return redirect(self.get_success_url())


class BillCancelView(LoginRequiredMixin, TemplateView):
    template_name = "registryform/bill_cancel.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        self.bill = get_object_or_404(
            Bill.objects.select_related("patient", "consultation_code"), pk=kwargs["pk"]
        )
        if self.bill.status == Bill.STATUS_CANCELLED:
            messages.error(request, _("This bill is already cancelled."))
            return redirect("bill_list")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["bill"] = self.bill
        return context

    def post(self, request, *args, **kwargs):
        self.bill.cancel()
        messages.success(request, _("Bill cancelled."))
        return redirect("bill_list")


def _bill_total_expression():
    return ExpressionWrapper(
        F("consultation_code__fixed_cost") + F("additional_cost"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )


class BillReportView(LoginRequiredMixin, TemplateView):
    """Daily/monthly totals of paid bills, by payment method and by doctor."""

    template_name = "registryform/bill_report.html"

    def get_period(self):
        form = BillReportForm(self.request.GET or None)
        today = timezone.localdate()
        if form.is_valid():
            period = form.cleaned_data["period"]
            day = form.cleaned_data["date"]
        else:
            period = BillReportForm.PERIOD_DAY
            day = today
            form = BillReportForm(initial={"period": period, "date": day})

        if period == BillReportForm.PERIOD_MONTH:
            first = day.replace(day=1)
            next_first = (first + timedelta(days=32)).replace(day=1)
        else:
            first = day
            next_first = day + timedelta(days=1)
        start = timezone.make_aware(datetime.combine(first, time.min))
        end = timezone.make_aware(datetime.combine(next_first, time.min))
        return form, period, first, start, end

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form, period, first, start, end = self.get_period()
        paid = Bill.objects.filter(
            status=Bill.STATUS_PAID, paid_at__gte=start, paid_at__lt=end
        )
        total = _bill_total_expression()

        method_labels = dict(Bill.PAYMENT_METHOD_CHOICES)
        by_method = list(
            paid.values("payment_method", "currency")
            .annotate(total=Sum(total), count=Count("pk"))
            .order_by("currency", "payment_method")
        )
        for row in by_method:
            row["label"] = method_labels.get(row["payment_method"], row["payment_method"])

        by_doctor = list(
            paid.annotate(doctor_pk=Coalesce("visit__doctor", "admission__doctor"))
            .values("doctor_pk", "currency")
            .annotate(total=Sum(total), count=Count("pk"))
            .order_by("currency", "doctor_pk")
        )
        doctors = Doctor.objects.in_bulk(
            [row["doctor_pk"] for row in by_doctor if row["doctor_pk"]]
        )
        for row in by_doctor:
            doctor = doctors.get(row["doctor_pk"])
            row["doctor"] = doctor
        by_doctor.sort(
            key=lambda r: (
                r["currency"],
                r["doctor"] is None,
                (r["doctor"].last_name, r["doctor"].first_name) if r["doctor"] else ("", ""),
            )
        )

        context.update(
            form=form,
            period=period,
            period_start=first,
            by_method=by_method,
            by_doctor=by_doctor,
            totals=list(
                paid.values("currency")
                .annotate(total=Sum(total), count=Count("pk"))
                .order_by("currency")
            ),
        )
        return context
