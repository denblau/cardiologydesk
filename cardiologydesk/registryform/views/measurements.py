
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    UpdateView,
)

from ..forms import (
    ClinicalMeasurementForm,
)
from ..models import (
    ClinicalMeasurement,
    Patient,
)
from .mixins import CreatedByMixin
from .params import _query_id


class ClinicalMeasurementListView(LoginRequiredMixin, ListView):
    model = ClinicalMeasurement
    template_name = "registryform/measurement_list.html"
    context_object_name = "measurements"

    def get_queryset(self):
        patient = get_object_or_404(Patient, pk=self.kwargs["patient_pk"])
        return patient.measurements.order_by("-measured_at", "-sequence")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patient"] = get_object_or_404(Patient, pk=self.kwargs["patient_pk"])
        return context


class ClinicalMeasurementCreateView(
    LoginRequiredMixin, CreatedByMixin, SuccessMessageMixin, CreateView
):
    model = ClinicalMeasurement
    form_class = ClinicalMeasurementForm
    template_name = "registryform/measurement_form.html"
    success_message = _("Measurement saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient_id = _query_id(self.request, "patient")
        if patient_id:
            patient = Patient.objects.filter(pk=patient_id).first()
            if patient:
                initial["patient"] = patient.pk
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient_id = _query_id(self.request, "patient")
        context["patient"] = (
            Patient.objects.filter(pk=patient_id).first() if patient_id else None
        )
        return context

    def get_success_url(self):
        assert self.object is not None
        patient_id = self.object.patient_id
        return reverse(
            "measurement_list", kwargs={"patient_pk": patient_id}
        )


class ClinicalMeasurementEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = ClinicalMeasurement
    form_class = ClinicalMeasurementForm
    template_name = "registryform/measurement_form.html"
    success_message = _("Measurement updated successfully.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patient"] = self.object.patient
        return context

    def get_success_url(self):
        return reverse(
            "measurement_list", kwargs={"patient_pk": self.object.patient_id}
        )


class ClinicalMeasurementDeleteView(LoginRequiredMixin, DeleteView):
    model = ClinicalMeasurement
    template_name = "registryform/confirm_delete.html"

    def form_valid(self, form):
        messages.success(self.request, _("Measurement deleted successfully."))
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            "measurement_list", kwargs={"patient_pk": self.object.patient_id}
        )
