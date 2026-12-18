
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from ..forms import (
    PatientForm,
)
from ..models import (
    Allergy,
    Bill,
    Diagnosis,
    MedicationEntry,
    Patient,
    Visit,
)
from .mixins import PatientTabMixin, SearchableListMixin
from .params import _query_flag
from .trends import measurement_trends


class PatientCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_message = _("Patient saved successfully.")

    def get_success_url(self):
        return reverse("patient_detail", args=[self.object.pk])


class PatientListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Patient
    template_name = "registryform/list_patients.html"
    context_object_name = "patients"
    paginate_by = 25
    ordering = ("last_name", "first_name", "pk")
    search_fields = ["first_name", "last_name"]
    search_by_pk = True

    def get_queryset(self):
        qs = super().get_queryset()
        if not _query_flag(self.request, "archived"):
            qs = qs.active()
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["show_archived"] = _query_flag(self.request, "archived")
        return context


class PatientEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_message = _("Patient saved successfully.")

    def get_success_url(self):
        return reverse("patient_detail", args=[self.object.pk])


class PatientDetailView(LoginRequiredMixin, PatientTabMixin, TemplateView):
    """The patient page (#55): an overview of the patient's record."""

    template_name = "registryform/patient_detail.html"
    patient_tab = "patient_detail"
    unpaid_bills_shown = 5

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient = self.patient
        now = timezone.now()
        visits = patient.visit_set.exclude(status__in=Visit.INACTIVE_STATUSES).select_related(
            "doctor", "room"
        )
        admissions = patient.admission_set.select_related("doctor", "bed__room")
        unpaid = patient.bills.filter(status=Bill.STATUS_UNPAID)
        measurements = list(patient.measurements.defer("notes"))
        context.update(
            last_visit=visits.filter(start_time__lt=now).order_by("-start_time").first(),
            next_visit=visits.filter(start_time__gte=now).order_by("start_time").first(),
            current_admission=admissions.filter(
                admission_date__lte=now, discharge_date__gt=now
            ).first(),
            next_admission=admissions.filter(admission_date__gt=now)
            .order_by("admission_date")
            .first(),
            latest_measurement=measurements[0] if measurements else None,
            trends=measurement_trends(measurements),
            medication_entries=Allergy.flag_medication(
                MedicationEntry.objects.filter(plan__patient=patient),
                context["patient_allergies"],
            ),
            unpaid_bills=unpaid.select_related("consultation_code").order_by("created_at", "pk")[
                : self.unpaid_bills_shown
            ],
            unpaid_count=unpaid.count(),
            unpaid_totals=patient.unpaid_bill_totals(),
            active_diagnoses=patient.diagnoses.filter(
                status=Diagnosis.Status.ACTIVE
            ).select_related("code"),
        )
        return context


class PatientVisitsView(LoginRequiredMixin, PatientTabMixin, ListView):
    template_name = "registryform/patient_visits.html"
    context_object_name = "visits"
    paginate_by = 25
    patient_tab = "patient_visits"

    def get_queryset(self):
        return self.patient.visit_set.select_related("doctor", "room", "note").order_by(
            "-start_time", "-pk"
        )


class PatientAdmissionsView(LoginRequiredMixin, PatientTabMixin, ListView):
    template_name = "registryform/patient_admissions.html"
    context_object_name = "admissions"
    paginate_by = 25
    patient_tab = "patient_admissions"

    def get_queryset(self):
        return self.patient.admission_set.select_related("doctor", "bed__room").order_by(
            "-admission_date", "-pk"
        )


class PatientBillsView(LoginRequiredMixin, PatientTabMixin, ListView):
    template_name = "registryform/patient_bills.html"
    context_object_name = "bills"
    paginate_by = 25
    patient_tab = "patient_bills"

    def get_queryset(self):
        return self.patient.bills.select_related("consultation_code", "visit", "admission")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unpaid_totals"] = self.patient.unpaid_bill_totals()
        return context


class PatientArchiveView(LoginRequiredMixin, DetailView):
    """Archive a patient instead of deleting their records (#52).

    GET shows a confirmation page listing any upcoming visits or admissions
    that block archiving; POST archives. Hard delete is admin-only.
    """

    model = Patient
    template_name = "registryform/patient_archive.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        visits, admissions = self.object.upcoming_bookings()
        context["upcoming_visits"] = visits.select_related("room")
        context["upcoming_admissions"] = admissions.select_related("bed__room")
        return context

    def post(self, request, pk):
        patient = self.get_object()
        try:
            patient.archive(request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return redirect("patient_archive", pk=patient.pk)
        messages.success(
            request, _("%(patient)s was archived.") % {"patient": patient.full_name}
        )
        return redirect("patient_list")


class PatientRestoreView(LoginRequiredMixin, View):
    """POST-only: bring an archived patient back (#52)."""

    def post(self, request, pk):
        patient = get_object_or_404(Patient, pk=pk)
        patient.restore()
        messages.success(
            request, _("%(patient)s was restored.") % {"patient": patient.full_name}
        )
        return redirect("patient_detail", pk=patient.pk)
