
from django.contrib import messages
from django.db.models import (
    ProtectedError,
    Q,
)
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _

from ..models import (
    Allergy,
    Bill,
    Patient,
    local_day_range,
)
from ..models.billing import PROTECTED_DELETE_MESSAGE
from .params import _parse_positive_int, _parse_query_date

# Tabs of the patient page (#55): (URL name, label), in display order.
PATIENT_TABS = [
    ("patient_detail", _("Overview")),
    ("patient_visits", _("Visits")),
    ("patient_admissions", _("Admissions")),
    ("measurement_list", _("Measurements")),
    ("medication_plan", _("Medication")),
    ("patient_bills", _("Bills")),
    ("allergy_list", _("Allergies")),
    ("diagnosis_list", _("Diagnoses")),
]


class PaginationContextMixin:
    """Context for `includes/pagination.html`: page links that keep the filters."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if context.get("paginator") is None:
            return context
        query_params = self.request.GET.copy()
        query_params.pop("page", None)
        context["pagination_query"] = query_params.urlencode()
        context["pagination_page_range"] = context["paginator"].get_elided_page_range(
            context["page_obj"].number
        )
        return context


class PatientTabMixin(PaginationContextMixin):
    """A page of the patient record (#55): header, actions and tabs.

    Set `patient_tab` to the tab's URL name. The patient comes from the
    `patient_pk` URL kwarg (or `pk` for the overview).
    """

    patient_tab = ""

    @cached_property
    def patient(self):
        pk = self.kwargs.get("patient_pk", self.kwargs.get("pk"))
        return get_object_or_404(Patient, pk=pk)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patient"] = self.patient
        # Shown as a red banner in includes/patient_header.html (#60).
        context["patient_allergies"] = Allergy.for_patient(self.patient)
        context["patient_tabs"] = [
            {
                "url": reverse(url_name, args=[self.patient.pk]),
                "label": label,
                "active": url_name == self.patient_tab,
            }
            for url_name, label in PATIENT_TABS
        ]
        return context


class InitialFromQueryMixin:
    initial_from_query = {}

    def get_initial(self):
        initial = super().get_initial()
        for field, parser in self.initial_from_query.items():
            value = parser(self.request.GET.get(field))
            if value is not None:
                initial[field] = value
        return initial


class DeleteSuccessMessageMixin:
    delete_success_message = None

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, self.delete_success_message)
        return response


class PatientDatalistMixin:
    """Injects the patient queryset into template context for datalist rendering.

    Uses the form's own patient choices when it has them, so the datalist
    offers exactly the patients the form accepts (e.g. no archived patients
    for a new booking, #52).
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context.get("form")
        if form is not None and "patient" in form.fields:
            patients = list(form.fields["patient"].queryset)
        else:
            patients = list(Patient.objects.active().by_name())
        # The picker shows the chosen patient's allergies (#60).
        summaries = Allergy.summaries_by_patient([p.pk for p in patients])
        for patient in patients:
            patient.allergy_summary = summaries.get(patient.pk, "")
        context["patients"] = patients
        return context


class CreatedByMixin:
    """Stamp ``created_by`` with the signed-in user on create (#69)."""

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class SearchableListMixin(PaginationContextMixin):
    """`?q=` search over `search_fields`; with `search_by_pk`, a number also matches the ID."""

    search_fields = []
    search_by_pk = False

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q and self.search_fields:
            query = Q()
            for field in self.search_fields:
                query |= Q(**{f"{field}__icontains": q})
            pk = _parse_positive_int(q) if self.search_by_pk else None
            if pk:
                query |= Q(pk=pk)
            qs = qs.filter(query)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        return context


class DateRangeFilterMixin:
    """Filter a list by `?from=` and `?to=` dates (inclusive, local days).

    Set `date_range_field` to the datetime field to filter on.
    """

    date_range_field = None

    def _date_range(self):
        return (
            _parse_query_date(self.request.GET.get("from")),
            _parse_query_date(self.request.GET.get("to")),
        )

    def get_queryset(self):
        qs = super().get_queryset()
        date_from, date_to = self._date_range()
        if date_from:
            qs = qs.filter(**{f"{self.date_range_field}__gte": local_day_range(date_from)[0]})
        if date_to:
            qs = qs.filter(**{f"{self.date_range_field}__lt": local_day_range(date_to)[1]})
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["date_from"], context["date_to"] = self._date_range()
        return context


class ProtectedDeleteMixin(DeleteSuccessMessageMixin):
    """Refuse deletes that would remove paid or cancelled bills (#68).

    Subclasses set ``delete_success_message``. The confirm page lists the
    blocking bills; ``ProtectedError`` from the model is the backstop.
    """

    delete_success_message = None

    def get_finalized_bills(self):
        return self.object.bills.exclude(status=Bill.STATUS_UNPAID)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["finalized_bills"] = self.get_finalized_bills()
        return context

    def form_valid(self, form):
        if self.get_finalized_bills().exists():
            messages.error(self.request, PROTECTED_DELETE_MESSAGE)
            return redirect(self.request.path)
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, PROTECTED_DELETE_MESSAGE)
            return redirect(self.request.path)
        return response
