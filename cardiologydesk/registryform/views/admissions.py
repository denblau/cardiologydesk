
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views import View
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
from .params import _next_url, _parse_positive_int, _parse_query_datetime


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


class AdmissionPeriod(models.TextChoices):
    """Admissions list filter: where the stay is relative to now."""

    CURRENT = "current", _("In the ward now")
    UPCOMING = "upcoming", _("Upcoming")
    PAST = "past", _("Discharged")


class AdmissionListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Admission
    template_name = "registryform/list_admissions.html"
    context_object_name = "admissions"
    paginate_by = 25
    ordering = ("-admission_date", "-pk")
    search_fields = ["patient__first_name", "patient__last_name"]

    def _period(self):
        period = self.request.GET.get("period", "").strip()
        return period if period in AdmissionPeriod.values else ""

    def get_queryset(self):
        qs = super().get_queryset().select_related("patient", "doctor", "bed", "bed__room")
        now = timezone.now()
        period = self._period()
        if period == AdmissionPeriod.CURRENT:
            qs = qs.filter(admission_date__lte=now, discharge_date__gt=now)
        elif period == AdmissionPeriod.UPCOMING:
            qs = qs.filter(admission_date__gt=now)
        elif period == AdmissionPeriod.PAST:
            qs = qs.filter(discharge_date__lte=now)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["period_choices"] = AdmissionPeriod.choices
        context["selected_period"] = self._period()
        return context


class AdmissionDischargeView(LoginRequiredMixin, View):
    """POST-only: discharge a patient who is in the ward now (review #15)."""

    def post(self, request, pk):
        admission = get_object_or_404(Admission.objects.select_related("patient"), pk=pk)
        try:
            admission.discharge()
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(
                request,
                _("%(patient)s was discharged.") % {"patient": admission.patient.full_name},
            )
        return redirect(_next_url(request, reverse("admission_list")))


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
