
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    TemplateView,
    UpdateView,
)

from ..forms import (
    MedicationEntryForm,
)
from ..models import (
    MedicationEntry,
    MedicationPlan,
    Patient,
)
from .params import _query_id


class MedicationPlanView(LoginRequiredMixin, TemplateView):
    template_name = "registryform/medication_plan.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient = get_object_or_404(Patient, pk=self.kwargs["patient_pk"])
        plan, _ = MedicationPlan.objects.get_or_create(patient=patient)
        context["patient"] = patient
        context["plan"] = plan
        context["entries"] = plan.entries.all()
        return context


class MedicationEntryCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = MedicationEntry
    form_class = MedicationEntryForm
    template_name = "registryform/medication_entry_form.html"
    success_message = _("Medication added successfully.")

    def _get_plan(self):
        plan_pk = _query_id(self.request, "plan")
        return MedicationPlan.objects.filter(pk=plan_pk).first() if plan_pk else None

    def get_initial(self):
        initial = super().get_initial()
        plan = self._get_plan()
        if plan:
            initial["plan"] = plan.pk
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["plan"] = self._get_plan()
        return context

    def get_success_url(self):
        assert self.object is not None
        plan = self.object.plan
        return reverse(
            "medication_plan", kwargs={"patient_pk": plan.patient_id}
        )


class MedicationEntryEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = MedicationEntry
    form_class = MedicationEntryForm
    template_name = "registryform/medication_entry_form.html"
    success_message = _("Medication updated successfully.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["plan"] = self.object.plan
        return context

    def get_success_url(self):
        return reverse(
            "medication_plan", kwargs={"patient_pk": self.object.plan.patient_id}
        )


class MedicationEntryDeleteView(LoginRequiredMixin, DeleteView):
    model = MedicationEntry
    template_name = "registryform/confirm_delete.html"

    def form_valid(self, form):
        messages.success(self.request, _("Medication removed successfully."))
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            "medication_plan", kwargs={"patient_pk": self.object.plan.patient_id}
        )
