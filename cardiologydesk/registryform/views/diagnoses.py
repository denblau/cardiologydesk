from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    TemplateView,
    UpdateView,
)

from ..forms import DiagnosisForm
from ..models import Diagnosis, Patient
from .mixins import CreatedByMixin, DeleteSuccessMessageMixin, PatientTabMixin
from .params import _next_url, _query_id, _query_next_url


class DiagnosisListView(LoginRequiredMixin, PatientTabMixin, TemplateView):
    """The patient's problem list (#61): active diagnoses first."""

    template_name = "registryform/diagnosis_list.html"
    patient_tab = "diagnosis_list"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["diagnoses"] = self.patient.diagnoses.select_related(
            "code", "visit", "admission"
        )
        return context


class DiagnosisFormMixin:
    model = Diagnosis
    form_class = DiagnosisForm
    template_name = "registryform/diagnosis_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["patient"] = self.patient
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patient"] = self.patient
        context["diagnosis_codes"] = context["form"].fields["code"].queryset
        # Opened from a visit's notes page: go back there afterwards (#62).
        context["next_url"] = _query_next_url(self.request, "")
        context["cancel_url"] = context["next_url"] or reverse(
            "diagnosis_list", args=[self.patient.pk]
        )
        return context

    def get_success_url(self):
        return _next_url(self.request, reverse("diagnosis_list", args=[self.patient.pk]))


class DiagnosisCreateView(
    LoginRequiredMixin, CreatedByMixin, DiagnosisFormMixin, SuccessMessageMixin, CreateView
):
    """Add a diagnosis; ``?visit=`` or ``?admission=`` links it to that encounter."""

    success_message = _("Diagnosis added.")

    @cached_property
    def patient(self):
        return get_object_or_404(Patient, pk=self.kwargs["patient_pk"])

    def get_initial(self):
        initial = super().get_initial()
        for field in ("visit", "admission"):
            pk = _query_id(self.request, field)
            # Only the patient's own encounters; anything else is ignored.
            if pk and getattr(self.patient, f"{field}_set").filter(pk=pk).exists():
                initial[field] = pk
        return initial


class DiagnosisEditView(LoginRequiredMixin, DiagnosisFormMixin, SuccessMessageMixin, UpdateView):
    success_message = _("Diagnosis updated.")

    @cached_property
    def patient(self):
        return self.object.patient


class DiagnosisDeleteView(LoginRequiredMixin, DeleteSuccessMessageMixin, DeleteView):
    model = Diagnosis
    template_name = "registryform/confirm_delete.html"
    delete_success_message = _("Diagnosis removed.")

    def get_success_url(self):
        return reverse("diagnosis_list", args=[self.object.patient_id])
