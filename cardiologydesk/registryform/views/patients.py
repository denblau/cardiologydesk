
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    UpdateView,
)

from ..forms import (
    PatientForm,
)
from ..models import (
    Bill,
    Patient,
)
from .mixins import SearchableListMixin
from .params import _query_flag


class PatientCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_url = reverse_lazy("patient_list")
    success_message = _("Patient saved successfully.")


class PatientListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Patient
    template_name = "registryform/list_patients.html"
    context_object_name = "patients"
    paginate_by = 25
    ordering = ("pk",)
    search_fields = ["first_name", "last_name"]

    def get_queryset(self):
        qs = super().get_queryset()
        if not _query_flag(self.request, "archived"):
            qs = qs.active()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["show_archived"] = _query_flag(self.request, "archived")
        return context


class PatientEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_url = reverse_lazy("patient_list")
    success_message = _("Patient saved successfully.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bills = list(
            self.object.bills.select_related("consultation_code", "visit", "admission")
        )
        context["patient_bills"] = bills
        unpaid_totals = {}
        for bill in bills:
            if bill.status == Bill.STATUS_UNPAID:
                unpaid_totals[bill.currency] = (
                    unpaid_totals.get(bill.currency, 0) + bill.total_cost
                )
        context["unpaid_totals"] = sorted(unpaid_totals.items())
        return context


class PatientArchiveView(LoginRequiredMixin, DetailView):
    """Archive a patient instead of deleting their records (#52).

    GET shows a confirmation page listing any upcoming visits or admissions
    that block archiving; POST archives. Hard delete is admin-only.
    """

    model = Patient
    template_name = "registryform/patient_archive.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        visits, admissions = self.object.upcoming_bookings()
        context["upcoming_visits"] = visits.select_related("room")
        context["upcoming_admissions"] = admissions.select_related("bed__room")
        return context

    def post(self, request, pk):
        patient = self.get_object()
        try:
            patient.archive(request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return redirect("patient_archive", pk=patient.pk)
        messages.success(
            request, _("%(patient)s was archived.") % {"patient": patient.full_name}
        )
        return redirect("patient_list")


class PatientRestoreView(LoginRequiredMixin, View):
    """POST-only: bring an archived patient back (#52)."""

    def post(self, request, pk):
        patient = get_object_or_404(Patient, pk=pk)
        patient.restore()
        messages.success(
            request, _("%(patient)s was restored.") % {"patient": patient.full_name}
        )
        return redirect("patient_edit", pk=patient.pk)
