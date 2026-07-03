from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    TemplateView,
    UpdateView,
)

from .forms import (
    AdmissionForm,
    BillForm,
    ClinicalMeasurementForm,
    MedicationEntryForm,
    PatientForm,
    VisitForm,
)
from .models import (
    Admission,
    Bill,
    ClinicalMeasurement,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Visit,
)


class PatientDatalistMixin:
    """Injects the patient queryset into template context for datalist rendering."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patients"] = Patient.objects.order_by("lastname", "firstname", "pk")
        return context


class HomePageView(TemplateView):
    template_name = "registryform/home.html"


class DeskView(TemplateView):
    template_name = "registryform/desk.html"


class AboutPageView(TemplateView):
    template_name = "registryform/about.html"


class PatientCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_url = "/patients"
    success_message = _("Patient saved successfully.")


class VisitCreateView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = "/visits"
    success_message = _("Visit saved successfully.")


class PatientListView(LoginRequiredMixin, ListView):
    model = Patient
    template_name = "registryform/list_patients.html"
    context_object_name = "patients"

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(firstname__icontains=q) | Q(lastname__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        return context


class VisitListView(LoginRequiredMixin, ListView):
    model = Visit
    template_name = "registryform/list_visits.html"
    context_object_name = "visits"

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(patientnumber__firstname__icontains=q)
                | Q(patientnumber__lastname__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        return context


class PatientEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_url = "/patients"
    success_message = _("Patient saved successfully.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patient_bills"] = self.object.bills.select_related(
            "consultation_code", "visit", "admission"
        )
        return context


class VisitEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = "/visits"
    success_message = _("Visit saved successfully.")


class PatientDeleteView(LoginRequiredMixin, DeleteView):
    model = Patient
    template_name = "registryform/confirm_delete.html"
    success_url = "/patients"

    def form_valid(self, form):
        messages.success(self.request, _("Patient deleted successfully."))
        return super().form_valid(form)


class VisitDeleteView(LoginRequiredMixin, DeleteView):
    model = Visit
    template_name = "registryform/confirm_delete.html"
    success_url = "/visits"

    def form_valid(self, form):
        messages.success(self.request, _("Visit deleted successfully."))
        return super().form_valid(form)


class AdmissionCreateView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = "/admissions"
    success_message = _("Admission saved successfully.")


class AdmissionListView(LoginRequiredMixin, ListView):
    model = Admission
    template_name = "registryform/list_admissions.html"
    context_object_name = "admissions"

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("patient", "doctor", "bed", "bed__room")
        )
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(patient__firstname__icontains=q) | Q(patient__lastname__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        return context


class AdmissionEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = "/admissions"
    success_message = _("Admission saved successfully.")


class AdmissionDeleteView(LoginRequiredMixin, DeleteView):
    model = Admission
    template_name = "registryform/confirm_delete.html"
    success_url = "/admissions"

    def form_valid(self, form):
        messages.success(self.request, _("Admission deleted successfully."))
        return super().form_valid(form)


class BillListView(LoginRequiredMixin, ListView):
    model = Bill
    template_name = "registryform/list_bills.html"
    context_object_name = "bills"

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("patient", "visit", "admission", "consultation_code")
        )
        q = self.request.GET.get("q", "").strip()
        patient_id = self.request.GET.get("patient", "").strip()
        visit_id = self.request.GET.get("visit", "").strip()
        admission_id = self.request.GET.get("admission", "").strip()

        if q:
            qs = qs.filter(
                Q(patient__firstname__icontains=q)
                | Q(patient__lastname__icontains=q)
                | Q(consultation_code__code__icontains=q)
            )

        if patient_id:
            qs = qs.filter(patient_id=patient_id)

        if visit_id:
            qs = qs.filter(visit_id=visit_id)

        if admission_id:
            qs = qs.filter(admission_id=admission_id)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient_id = self.request.GET.get("patient", "").strip()
        visit_id = self.request.GET.get("visit", "").strip()
        admission_id = self.request.GET.get("admission", "").strip()
        context["search_query"] = self.request.GET.get("q", "")
        context["selected_patient"] = (
            Patient.objects.filter(pk=patient_id).first() if patient_id else None
        )
        context["selected_visit"] = (
            Visit.objects.select_related("patientnumber").filter(pk=visit_id).first()
            if visit_id
            else None
        )
        context["selected_admission"] = (
            Admission.objects.select_related("patient").filter(pk=admission_id).first()
            if admission_id
            else None
        )
        return context


class BillCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Bill
    form_class = BillForm
    template_name = "registryform/bill_form.html"
    success_url = "/bills"
    success_message = _("Bill saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient_id = self.request.GET.get("patient", "").strip()
        visit_id = self.request.GET.get("visit", "").strip()
        admission_id = self.request.GET.get("admission", "").strip()

        if visit_id:
            visit = Visit.objects.filter(pk=visit_id).first()
            if visit:
                initial["visit"] = visit.pk
                initial["patient"] = visit.patientnumber_id

        if admission_id:
            admission = Admission.objects.filter(pk=admission_id).first()
            if admission:
                initial["admission"] = admission.pk
                initial["patient"] = admission.patient_id

        if patient_id and "patient" not in initial:
            patient = Patient.objects.filter(pk=patient_id).first()
            if patient:
                initial["patient"] = patient.pk

        return initial


class BillEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Bill
    form_class = BillForm
    template_name = "registryform/bill_form.html"
    success_url = "/bills"
    success_message = _("Bill saved successfully.")


class BillDeleteView(LoginRequiredMixin, DeleteView):
    model = Bill
    template_name = "registryform/confirm_delete.html"
    success_url = "/bills"

    def form_valid(self, form):
        messages.success(self.request, _("Bill deleted successfully."))
        return super().form_valid(form)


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
        plan_pk = self.request.GET.get("plan", "").strip()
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
        return reverse(
            "medication_plan", kwargs={"patient_pk": self.object.plan.patient_id}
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
    LoginRequiredMixin, SuccessMessageMixin, CreateView
):
    model = ClinicalMeasurement
    form_class = ClinicalMeasurementForm
    template_name = "registryform/measurement_form.html"
    success_message = _("Measurement saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient_id = self.request.GET.get("patient", "").strip()
        if patient_id:
            patient = Patient.objects.filter(pk=patient_id).first()
            if patient:
                initial["patient"] = patient.pk
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient_id = self.request.GET.get("patient", "").strip()
        context["patient"] = (
            Patient.objects.filter(pk=patient_id).first() if patient_id else None
        )
        return context

    def get_success_url(self):
        return reverse(
            "measurement_list", kwargs={"patient_pk": self.object.patient_id}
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
