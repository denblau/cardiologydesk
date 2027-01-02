
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import ProtectedError
from django.shortcuts import redirect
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
from .mixins import (
    CreatedByMixin,
    DeleteSuccessMessageMixin,
    PatientDatalistMixin,
    PatientTabMixin,
)
from .params import _query_id
from .trends import measurement_trends


class ClinicalMeasurementListView(LoginRequiredMixin, PatientTabMixin, ListView):
    model = ClinicalMeasurement
    template_name = "registryform/measurement_list.html"
    context_object_name = "measurements"
    patient_tab = "measurement_list"

    def get_queryset(self):
        return self.patient.measurements.order_by("-measured_at", "-sequence")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["trends"] = measurement_trends(self.object_list)
        return context


class ClinicalMeasurementCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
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


class ClinicalMeasurementDeleteView(LoginRequiredMixin, DeleteSuccessMessageMixin, DeleteView):
    model = ClinicalMeasurement
    template_name = "registryform/confirm_delete.html"

    delete_success_message = _("Measurement deleted successfully.")

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, _("A measurement linked to an ECG cannot be deleted."))
            return redirect(self.get_success_url())

    def get_success_url(self):
        return reverse(
            "measurement_list", kwargs={"patient_pk": self.object.patient_id}
        )
