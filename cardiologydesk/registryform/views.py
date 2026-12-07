from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.db.models import (
    Count,
    DecimalField,
    ExpressionWrapper,
    F,
    ProtectedError,
    Q,
    Sum,
)
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views import View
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
    BillPaymentForm,
    BillReportForm,
    ClinicalMeasurementForm,
    MedicationEntryForm,
    PatientForm,
    VisitForm,
)
from .models import (
    Admission,
    Bed,
    Bill,
    ClinicalMeasurement,
    Doctor,
    Encounter,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)


class PatientDatalistMixin:
    """Injects the patient queryset into template context for datalist rendering."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patients"] = Patient.objects.order_by("lastname", "firstname", "pk")
        return context


class CreatedByMixin:
    """Stamp ``created_by`` with the signed-in user on create (#69)."""

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class SearchableListMixin:
    search_fields = []

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q and self.search_fields:
            query = Q()
            for field in self.search_fields:
                query |= Q(**{f"{field}__icontains": q})
            qs = qs.filter(query)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        return context


class HomePageView(TemplateView):
    template_name = "registryform/home.html"


class DeskView(LoginRequiredMixin, TemplateView):
    """Dashboard (#46): an overview of today's work and open items.

    Uses a fixed number of queries and only unencrypted fields (names, times,
    amounts), so no PHI is decrypted in bulk.
    """

    template_name = "registryform/desk.html"
    list_limit = 8
    activity_limit = 10

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        today = timezone.localdate()
        day_start = timezone.make_aware(datetime.combine(today, time.min))
        day_end = day_start + timedelta(days=1)
        context.update(self._visits_today(day_start, day_end))
        context.update(self._admissions_and_beds(now))
        context.update(self._new_patients(today, day_start))
        context.update(self._unpaid_bills())
        context["recent_activity"] = self._recent_activity()
        return context

    def _visits_today(self, day_start, day_end):
        # One query for the whole day; "mine" is filtered in Python.
        visits = list(
            Visit.objects.filter(visitdatetime__gte=day_start, visitdatetime__lt=day_end)
            .select_related("patientnumber", "doctor", "room")
            .order_by("visitdatetime", "pk")
        )
        own_doctor = Doctor.objects.filter(user=self.request.user).first()
        shown = [v for v in visits if v.doctor_id == own_doctor.pk] if own_doctor else visits
        upcoming = [v for v in shown if v.is_active and v.status != Visit.STATUS_COMPLETED]
        return {
            "own_doctor": own_doctor,
            "visits_today_total": sum(1 for v in visits if v.is_active),
            "visits_today_done": sum(
                1 for v in visits if v.status == Visit.STATUS_COMPLETED
            ),
            "visits_today_waiting": sum(
                1 for v in visits if v.status == Visit.STATUS_CHECKED_IN
            ),
            "today_visits": upcoming[: self.list_limit],
            "today_visits_more": max(0, len(upcoming) - self.list_limit),
            "today_visits_mine_count": len(shown),
        }

    def _admissions_and_beds(self, now):
        current = list(
            Admission.objects.filter(admission_date__lte=now, discharge_date__gt=now)
            .select_related("patient", "doctor", "bed__room")
            .order_by("discharge_date", "pk")
        )
        occupied = {a.bed_id for a in current}
        wards = {}
        for bed in Bed.objects.select_related("room").order_by("room__name", "label"):
            ward = wards.setdefault(bed.room_id, {"name": bed.room.name, "free": 0, "total": 0})
            ward["total"] += 1
            if bed.pk not in occupied:
                ward["free"] += 1
        wards = list(wards.values())
        return {
            "current_admissions": current[: self.list_limit],
            "current_admissions_count": len(current),
            "current_admissions_more": max(0, len(current) - self.list_limit),
            "discharges_today": sum(
                1 for a in current if timezone.localdate(a.discharge_date) == timezone.localdate()
            ),
            "wards": wards,
            "free_beds": sum(w["free"] for w in wards),
            "total_beds": sum(w["total"] for w in wards),
        }

    def _new_patients(self, today, day_start):
        week_start = day_start - timedelta(days=today.weekday())
        month_start = day_start.replace(day=1)
        counts = Patient.objects.aggregate(
            week=Count("pk", filter=Q(registration_date__gte=week_start)),
            month=Count("pk", filter=Q(registration_date__gte=month_start)),
            total=Count("pk"),
        )
        return {
            "patients_week": counts["week"],
            "patients_month": counts["month"],
            "patients_total": counts["total"],
        }

    def _unpaid_bills(self):
        unpaid = Bill.objects.filter(status=Bill.STATUS_UNPAID)
        totals = list(
            unpaid.values("currency")
            .annotate(total=Sum(_bill_total_expression()), count=Count("pk"))
            .order_by("currency")
        )
        oldest = list(
            unpaid.select_related("patient", "consultation_code").order_by(
                "created_at", "pk"
            )[:5]
        )
        return {
            "unpaid_totals": totals,
            "unpaid_count": sum(t["count"] for t in totals),
            "oldest_unpaid": oldest,
        }

    def _recent_activity(self):
        """Latest changes across the main records, from django-simple-history.

        One query per model. Shows who did what to which record, by id only,
        so deleted records (and their patients) need no lookups.
        """
        sources = [
            (Patient, _("Patient"), "patient_edit"),
            (Visit, _("Visit"), "visit_edit"),
            (Admission, _("Admission"), "admission_edit"),
            (Bill, _("Bill"), "bill_edit"),
            (ClinicalMeasurement, _("Measurement"), "measurement_edit"),
        ]
        verbs = {"+": _("created"), "~": _("changed"), "-": _("deleted")}
        items = []
        for model, label, url_name in sources:
            rows = model.history.select_related("history_user").order_by(
                "-history_date"
            )[: self.activity_limit]
            for row in rows:
                items.append(
                    {
                        "when": row.history_date,
                        "user": row.history_user,
                        "verb": verbs.get(row.history_type, row.history_type),
                        "type": row.history_type,
                        "label": label,
                        "object_id": row.id,
                        "url": "" if row.history_type == "-" else reverse(url_name, args=[row.id]),
                    }
                )
        items.sort(key=lambda item: item["when"], reverse=True)
        # Collapse repeated edits of the same record by the same person
        # (e.g. a visit stepped through several statuses) into one line.
        collapsed = []
        for item in items:
            prev = collapsed[-1] if collapsed else None
            if prev and (prev["user"], prev["label"], prev["object_id"], prev["type"]) == (
                item["user"], item["label"], item["object_id"], item["type"]
            ):
                continue
            collapsed.append(item)
        return collapsed[: self.activity_limit]


class AboutPageView(TemplateView):
    template_name = "registryform/about.html"


# Largest primary key the database can hold (64-bit BigAutoField).
_MAX_PK = 2**63 - 1


def _parse_positive_int(value):
    """Return value as an int in 1.._MAX_PK, or None for anything else.

    isdecimal() rather than isdigit(): isdigit() accepts characters such as
    "²" that int() rejects. The upper bound keeps oversized numbers from
    overflowing the database integer in a filter (#93).
    """
    value = (value or "").strip()
    if value.isdecimal():
        number = int(value)
        if 0 < number <= _MAX_PK:
            return number
    return None


def _query_id(request, name):
    """Read an object ID from the query string; malformed values give None (#93).

    Use this for every ID taken from request.GET; never pass the raw value
    to a queryset filter.
    """
    return _parse_positive_int(request.GET.get(name))


def _parse_query_datetime(value):
    """Parse an ISO datetime query param; naive values are local (settings.TIME_ZONE)."""
    if not value:
        return None
    try:
        parsed = parse_datetime(value)
    except ValueError:
        return None
    if parsed and timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


def _parse_query_date(value):
    """Parse an ISO date query param; invalid dates such as 2026-02-30 give None (#93)."""
    try:
        return parse_date(value or "")
    except ValueError:
        return None


def _calendar_wall_time(value):
    """Local wall-clock ISO string without offset, for FullCalendar's UTC 'floating' mode."""
    return timezone.localtime(value).replace(tzinfo=None).isoformat()


def _filter_resource_queryset(qs, resource):
    if not resource:
        return qs
    kind, sep, pk = resource.partition(":")
    pk = _parse_positive_int(pk) if sep else None
    if kind == "doctor" and pk:
        return qs.filter(doctor_id=pk)
    if kind == "room" and pk:
        return qs.filter(room_id=pk)
    return qs


def _encounter_event(encounter):
    patient_name = f"{encounter.patient.firstname} {encounter.patient.lastname}"
    type_label = str(encounter.get_encounter_type_display())
    if encounter.visit_id:
        edit_url = reverse("visit_edit", args=[encounter.visit_id])
    elif encounter.admission_id:
        edit_url = reverse("admission_edit", args=[encounter.admission_id])
    else:
        edit_url = ""
    title = f"{patient_name} ({type_label})"
    color = "#20c997"  # admissions
    text_color = "#000000"
    class_names = []
    status = ""
    if encounter.visit_id:
        visit = encounter.visit
        status = visit.status
        color = visit.status_color
        text_color = visit.status_text_color
        if visit.status != Visit.STATUS_SCHEDULED:
            title = f"{title} · {visit.get_status_display()}"
        if not visit.is_active:
            class_names.append("encounter-inactive")
    return {
        "id": f"encounter-{encounter.pk}",
        "title": title,
        "start": _calendar_wall_time(encounter.start_time),
        "end": _calendar_wall_time(encounter.end_time),
        "color": color,
        "textColor": text_color,
        "classNames": class_names,
        "extendedProps": {
            "patient_id": encounter.patient_id,
            "doctor": f"{encounter.doctor.firstname} {encounter.doctor.lastname}"
            if encounter.doctor
            else "",
            "room": encounter.room.name if encounter.room else "",
            "bed": encounter.bed.label if encounter.bed else "",
            "visit_id": encounter.visit_id,
            "admission_id": encounter.admission_id,
            "edit_url": edit_url,
            "status": status,
        },
    }


class ScheduleView(LoginRequiredMixin, TemplateView):
    template_name = "registryform/schedule.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rooms"] = Room.objects.filter(room_type="examination").order_by("name")
        context["doctors"] = Doctor.objects.order_by("lastname", "firstname", "pk")
        context["initial_date"] = self.request.GET.get("date", "")
        context["time_zone"] = settings.TIME_ZONE
        context["visit_statuses"] = [
            (label, Visit.STATUS_STYLES[value][1])
            for value, label in Visit.STATUS_CHOICES
        ]
        return context


class ScheduleEventsView(LoginRequiredMixin, View):
    def get(self, request):
        start = _parse_query_datetime(request.GET.get("start", ""))
        end = _parse_query_datetime(request.GET.get("end", ""))
        resource = request.GET.get("resource", "").strip()

        qs = Encounter.objects.select_related("patient", "doctor", "room", "bed", "visit")
        if start:
            qs = qs.filter(end_time__gte=start)
        if end:
            qs = qs.filter(start_time__lt=end)
        qs = _filter_resource_queryset(qs, resource)

        events = [_encounter_event(encounter) for encounter in qs]
        return JsonResponse(events, safe=False)


class PatientCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_url = "/patients"
    success_message = _("Patient saved successfully.")


class VisitCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = "/visits"
    success_message = _("Visit saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient = _query_id(self.request, "patient")
        if patient:
            initial["patientnumber"] = patient
        room = _query_id(self.request, "room")
        if room:
            initial["room"] = room
        doctor = _query_id(self.request, "doctor")
        if doctor:
            initial["doctor"] = doctor
        duration = _parse_positive_int(self.request.GET.get("duration"))
        if duration:
            initial["duration"] = duration
        visitdatetime = _parse_query_datetime(self.request.GET.get("visitdatetime", ""))
        if visitdatetime:
            initial["visitdatetime"] = visitdatetime
        return initial


class PatientListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Patient
    template_name = "registryform/list_patients.html"
    context_object_name = "patients"
    search_fields = ["firstname", "lastname"]


class VisitListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Visit
    template_name = "registryform/list_visits.html"
    context_object_name = "visits"
    search_fields = ["patientnumber__firstname", "patientnumber__lastname"]

    def get_queryset(self):
        qs = super().get_queryset().select_related("patientnumber")
        status = self.request.GET.get("status", "").strip()
        if status in dict(Visit.STATUS_CHOICES):
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["status_choices"] = Visit.STATUS_CHOICES
        context["selected_status"] = self.request.GET.get("status", "")
        return context


class VisitTodayView(LoginRequiredMixin, ListView):
    """Daily reception list (#66), also the "My day" view for doctors (#69).

    Defaults to the signed-in user's own visits when the account is linked to
    a Doctor, and to all doctors otherwise (e.g. receptionists).
    """

    model = Visit
    template_name = "registryform/visit_today.html"
    context_object_name = "visits"

    def get_day(self):
        return _parse_query_date(self.request.GET.get("date")) or timezone.localdate()

    def get_doctor_filter(self):
        """Return (doctor_id or None, raw value for the select)."""
        raw = self.request.GET.get("doctor")
        if raw is None:
            own = Doctor.objects.filter(user=self.request.user).first()
            return (own.pk, str(own.pk)) if own else (None, "all")
        pk = _parse_positive_int(raw)
        return (pk, str(pk)) if pk else (None, "all")

    def get_queryset(self):
        day = self.get_day()
        start = timezone.make_aware(datetime.combine(day, time.min))
        end = start + timedelta(days=1)
        qs = (
            Visit.objects.filter(visitdatetime__gte=start, visitdatetime__lt=end)
            .select_related("patientnumber", "doctor", "room")
            .order_by("visitdatetime", "pk")
        )
        doctor_id, _raw = self.get_doctor_filter()
        if doctor_id:
            qs = qs.filter(doctor_id=doctor_id)
        room_id = _query_id(self.request, "room")
        if room_id:
            qs = qs.filter(room_id=room_id)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        day = self.get_day()
        _doctor_id, doctor_raw = self.get_doctor_filter()
        counts = {}
        for visit in context["visits"]:
            counts[visit.status] = counts.get(visit.status, 0) + 1
        context.update(
            day=day,
            is_today=day == timezone.localdate(),
            prev_day=day - timedelta(days=1),
            next_day=day + timedelta(days=1),
            doctors=Doctor.objects.order_by("lastname", "firstname", "pk"),
            rooms=Room.objects.filter(room_type="examination").order_by("name"),
            selected_doctor=doctor_raw,
            selected_room=self.request.GET.get("room", ""),
            status_counts=[
                (label, counts[value])
                for value, label in Visit.STATUS_CHOICES
                if counts.get(value)
            ],
        )
        return context


class VisitStatusView(LoginRequiredMixin, View):
    """POST-only: move a visit to another status (#66)."""

    def post(self, request, pk):
        visit = get_object_or_404(Visit.objects.select_related("patientnumber"), pk=pk)
        new_status = request.POST.get("status", "")
        try:
            visit.set_status(new_status)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(
                request,
                _("%(patient)s: %(status)s.")
                % {
                    "patient": f"{visit.patientnumber.firstname} {visit.patientnumber.lastname}",
                    "status": visit.get_status_display(),
                },
            )
        next_url = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            next_url = reverse("visit_today")
        return redirect(next_url)


class PatientEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = "registryform/patient_form.html"
    success_url = "/patients"
    success_message = _("Patient saved successfully.")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        bills = list(
            self.object.bills.select_related("consultation_code", "visit", "admission")
        )
        context["patient_bills"] = bills
        unpaid_totals = {}
        for bill in bills:
            if bill.status == Bill.STATUS_UNPAID:
                unpaid_totals[bill.currency] = (
                    unpaid_totals.get(bill.currency, 0) + bill.total_cost
                )
        context["unpaid_totals"] = sorted(unpaid_totals.items())
        return context


class VisitEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = "/visits"
    success_message = _("Visit saved successfully.")


PROTECTED_DELETE_MESSAGE = _(
    "Cannot delete this record because it has paid or cancelled bills. "
    "Bills with an invoice number must be kept."
)


class ProtectedDeleteMixin:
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
        messages.success(self.request, self.delete_success_message)
        return response


class PatientDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Patient
    template_name = "registryform/confirm_delete.html"
    success_url = "/patients"
    delete_success_message = _("Patient deleted successfully.")


class VisitDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Visit
    template_name = "registryform/confirm_delete.html"
    success_url = "/visits"
    delete_success_message = _("Visit deleted successfully.")


class AdmissionCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = "/admissions"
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
    search_fields = ["patient__firstname", "patient__lastname"]

    def get_queryset(self):
        qs = super().get_queryset()
        return qs.select_related("patient", "doctor", "bed", "bed__room")


class AdmissionEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Admission
    form_class = AdmissionForm
    template_name = "registryform/admission_form.html"
    success_url = "/admissions"
    success_message = _("Admission saved successfully.")


class AdmissionDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Admission
    template_name = "registryform/confirm_delete.html"
    success_url = "/admissions"
    delete_success_message = _("Admission deleted successfully.")


class BillListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Bill
    template_name = "registryform/list_bills.html"
    context_object_name = "bills"
    search_fields = ["patient__firstname", "patient__lastname", "consultation_code__code"]

    def get_queryset(self):
        qs = super().get_queryset().select_related("patient", "visit", "admission", "consultation_code")
        patient_id = _query_id(self.request, "patient")
        visit_id = _query_id(self.request, "visit")
        admission_id = _query_id(self.request, "admission")
        status = self.request.GET.get("status", "").strip()

        if patient_id:
            qs = qs.filter(patient_id=patient_id)

        if status in dict(Bill.STATUS_CHOICES):
            qs = qs.filter(status=status)

        if visit_id:
            qs = qs.filter(visit_id=visit_id)

        if admission_id:
            qs = qs.filter(admission_id=admission_id)

        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        patient_id = _query_id(self.request, "patient")
        visit_id = _query_id(self.request, "visit")
        admission_id = _query_id(self.request, "admission")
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
        context["status_choices"] = Bill.STATUS_CHOICES
        context["selected_status"] = self.request.GET.get("status", "")
        return context


class BillCreateView(LoginRequiredMixin, CreatedByMixin, SuccessMessageMixin, CreateView):
    model = Bill
    form_class = BillForm
    template_name = "registryform/bill_form.html"
    success_url = "/bills"
    success_message = _("Bill saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient_id = _query_id(self.request, "patient")
        visit_id = _query_id(self.request, "visit")
        admission_id = _query_id(self.request, "admission")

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


class UnpaidBillRequiredMixin:
    """Redirect with an error if the bill is no longer unpaid.

    Paid bills can only be cancelled and cancelled bills are final (#68).
    Place after LoginRequiredMixin so anonymous users are redirected to login.
    """

    def dispatch(self, request, *args, **kwargs):
        bill = get_object_or_404(Bill, pk=kwargs["pk"])
        if not bill.is_editable:
            messages.error(
                request,
                _("Only unpaid bills can be changed. Cancel the bill instead."),
            )
            return redirect("bill_list")
        return super().dispatch(request, *args, **kwargs)


class BillEditView(
    LoginRequiredMixin, UnpaidBillRequiredMixin, SuccessMessageMixin, UpdateView
):
    model = Bill
    form_class = BillForm
    template_name = "registryform/bill_form.html"
    success_url = "/bills"
    success_message = _("Bill saved successfully.")


class BillDeleteView(LoginRequiredMixin, UnpaidBillRequiredMixin, DeleteView):
    model = Bill
    template_name = "registryform/confirm_delete.html"
    success_url = "/bills"

    def form_valid(self, form):
        messages.success(self.request, _("Bill deleted successfully."))
        return super().form_valid(form)


class BillPayView(
    LoginRequiredMixin, UnpaidBillRequiredMixin, SuccessMessageMixin, UpdateView
):
    model = Bill
    form_class = BillPaymentForm
    template_name = "registryform/bill_pay.html"
    success_url = "/bills"
    success_message = _("Bill marked as paid.")

    def form_valid(self, form):
        self.object.mark_paid(form.cleaned_data["payment_method"])
        messages.success(self.request, self.success_message)
        return redirect(self.get_success_url())


class BillCancelView(LoginRequiredMixin, TemplateView):
    template_name = "registryform/bill_cancel.html"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)
        self.bill = get_object_or_404(
            Bill.objects.select_related("patient", "consultation_code"), pk=kwargs["pk"]
        )
        if self.bill.status == Bill.STATUS_CANCELLED:
            messages.error(request, _("This bill is already cancelled."))
            return redirect("bill_list")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["bill"] = self.bill
        return context

    def post(self, request, *args, **kwargs):
        self.bill.cancel()
        messages.success(request, _("Bill cancelled."))
        return redirect("bill_list")


def _bill_total_expression():
    return ExpressionWrapper(
        F("consultation_code__fixed_cost") + F("additional_cost"),
        output_field=DecimalField(max_digits=12, decimal_places=2),
    )


class BillReportView(LoginRequiredMixin, TemplateView):
    """Daily/monthly totals of paid bills, by payment method and by doctor."""

    template_name = "registryform/bill_report.html"

    def get_period(self):
        form = BillReportForm(self.request.GET or None)
        today = timezone.localdate()
        if form.is_valid():
            period = form.cleaned_data["period"]
            day = form.cleaned_data["date"]
        else:
            period = BillReportForm.PERIOD_DAY
            day = today
            form = BillReportForm(initial={"period": period, "date": day})

        if period == BillReportForm.PERIOD_MONTH:
            first = day.replace(day=1)
            next_first = (first + timedelta(days=32)).replace(day=1)
        else:
            first = day
            next_first = day + timedelta(days=1)
        start = timezone.make_aware(datetime.combine(first, time.min))
        end = timezone.make_aware(datetime.combine(next_first, time.min))
        return form, period, first, start, end

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form, period, first, start, end = self.get_period()
        paid = Bill.objects.filter(
            status=Bill.STATUS_PAID, paid_at__gte=start, paid_at__lt=end
        )
        total = _bill_total_expression()

        method_labels = dict(Bill.PAYMENT_METHOD_CHOICES)
        by_method = list(
            paid.values("payment_method", "currency")
            .annotate(total=Sum(total), count=Count("pk"))
            .order_by("currency", "payment_method")
        )
        for row in by_method:
            row["label"] = method_labels.get(row["payment_method"], row["payment_method"])

        by_doctor = list(
            paid.annotate(doctor_pk=Coalesce("visit__doctor", "admission__doctor"))
            .values("doctor_pk", "currency")
            .annotate(total=Sum(total), count=Count("pk"))
            .order_by("currency", "doctor_pk")
        )
        doctors = Doctor.objects.in_bulk(
            [row["doctor_pk"] for row in by_doctor if row["doctor_pk"]]
        )
        for row in by_doctor:
            doctor = doctors.get(row["doctor_pk"])
            row["doctor"] = doctor
        by_doctor.sort(
            key=lambda r: (
                r["currency"],
                r["doctor"] is None,
                (r["doctor"].lastname, r["doctor"].firstname) if r["doctor"] else ("", ""),
            )
        )

        context.update(
            form=form,
            period=period,
            period_start=first,
            by_method=by_method,
            by_doctor=by_doctor,
            totals=list(
                paid.values("currency")
                .annotate(total=Sum(total), count=Count("pk"))
                .order_by("currency")
            ),
        )
        return context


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
    LoginRequiredMixin, CreatedByMixin, SuccessMessageMixin, CreateView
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
        assert self.object is not None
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
