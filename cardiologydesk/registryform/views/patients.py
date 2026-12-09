
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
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
from .mixins import ProtectedDeleteMixin, SearchableListMixin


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


class PatientDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Patient
    template_name = "registryform/confirm_delete.html"
    success_url = reverse_lazy("patient_list")
    delete_success_message = _("Patient deleted successfully.")
