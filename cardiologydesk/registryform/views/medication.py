
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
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
)
from .mixins import DeleteSuccessMessageMixin, PatientTabMixin
from .params import _query_id


class MedicationPlanView(LoginRequiredMixin, PatientTabMixin, TemplateView):
    template_name = "registryform/medication_plan.html"
    patient_tab = "medication_plan"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        plan, _created = MedicationPlan.objects.get_or_create(patient=self.patient)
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


class MedicationEntryDeleteView(LoginRequiredMixin, DeleteSuccessMessageMixin, DeleteView):
    model = MedicationEntry
    template_name = "registryform/confirm_delete.html"

    delete_success_message = _("Medication removed successfully.")

    def get_success_url(self):
        return reverse(
            "medication_plan", kwargs={"patient_pk": self.object.plan.patient_id}
        )
