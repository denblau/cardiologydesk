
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
from .mixins import (
    CreatedByMixin,
    InitialFromQueryMixin,
    PatientDatalistMixin,
    ProtectedDeleteMixin,
    SearchableListMixin,
)
from .params import _parse_positive_int, _parse_query_datetime


class AdmissionCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, InitialFromQueryMixin,
    SuccessMessageMixin, CreateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = reverse_lazy("admission_list")
    success_message = _("Admission saved successfully.")

    initial_from_query = {
        "patient": _parse_positive_int, "doctor": _parse_positive_int,
        "bed": _parse_positive_int, "duration": _parse_positive_int,
        "admission_date": _parse_query_datetime,
    }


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
