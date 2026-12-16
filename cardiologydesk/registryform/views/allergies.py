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

from ..forms import AllergyForm
from ..models import Allergy, Patient
from .mixins import CreatedByMixin, DeleteSuccessMessageMixin, PatientTabMixin


class AllergyListView(LoginRequiredMixin, PatientTabMixin, TemplateView):
    """The patient's Allergies tab (#60). The header's banner lists them too."""

    template_name = "registryform/allergy_list.html"
    patient_tab = "allergy_list"


class AllergyFormMixin:
    model = Allergy
    form_class = AllergyForm
    template_name = "registryform/allergy_form.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patient"] = self.patient
        return context

    def get_success_url(self):
        return reverse("allergy_list", args=[self.patient.pk])


class AllergyCreateView(
    LoginRequiredMixin, CreatedByMixin, AllergyFormMixin, SuccessMessageMixin, CreateView
):
    success_message = _("Allergy recorded.")

    @cached_property
    def patient(self):
        return get_object_or_404(Patient, pk=self.kwargs["patient_pk"])

    def form_valid(self, form):
        form.instance.patient = self.patient
        return super().form_valid(form)


class AllergyEditView(LoginRequiredMixin, AllergyFormMixin, SuccessMessageMixin, UpdateView):
    success_message = _("Allergy updated.")

    @cached_property
    def patient(self):
        return self.object.patient


class AllergyDeleteView(LoginRequiredMixin, DeleteSuccessMessageMixin, DeleteView):
    model = Allergy
    template_name = "registryform/confirm_delete.html"
    delete_success_message = _("Allergy removed.")

    def get_success_url(self):
        return reverse("allergy_list", args=[self.object.patient_id])
