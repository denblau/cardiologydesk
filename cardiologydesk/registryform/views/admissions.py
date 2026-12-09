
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
    AdmissionForm,
)
from ..models import (
    Admission,
)
from .mixins import CreatedByMixin, PatientDatalistMixin, ProtectedDeleteMixin, SearchableListMixin
from .params import _parse_positive_int, _parse_query_datetime, _query_id


class AdmissionCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = reverse_lazy("admission_list")
    success_message = _("Admission saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient = _query_id(self.request, "patient")
        if patient:
            initial["patient"] = patient
        doctor = _query_id(self.request, "doctor")
        if doctor:
            initial["doctor"] = doctor
        bed = _query_id(self.request, "bed")
        if bed:
            initial["bed"] = bed
        duration = _parse_positive_int(self.request.GET.get("duration"))
        if duration:
            initial["duration"] = duration
        admission_date = _parse_query_datetime(
            self.request.GET.get("admission_date", "")
        )
        if admission_date:
            initial["admission_date"] = admission_date
        return initial


class AdmissionListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Admission
    template_name = "registryform/list_admissions.html"
    context_object_name = "admissions"
    paginate_by = 25
    ordering = ("pk",)
    search_fields = ["patient__first_name", "patient__last_name"]

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.select_related("patient", "doctor", "bed", "bed__room")


class AdmissionEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = reverse_lazy("admission_list")
    success_message = _("Admission saved successfully.")


class AdmissionDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Admission
    template_name = "registryform/confirm_delete.html"
    success_url = reverse_lazy("admission_list")
    delete_success_message = _("Admission deleted successfully.")
