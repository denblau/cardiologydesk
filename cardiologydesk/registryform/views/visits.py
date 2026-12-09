from datetime import datetime, time, timedelta

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    UpdateView,
)

from ..forms import (
    VisitForm,
)
from ..models import (
    Doctor,
    Room,
    Visit,
)
from .mixins import CreatedByMixin, PatientDatalistMixin, ProtectedDeleteMixin, SearchableListMixin
from .params import _parse_positive_int, _parse_query_date, _parse_query_datetime, _query_id


class VisitCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = reverse_lazy("visit_list")
    success_message = _("Visit saved successfully.")

    def get_initial(self):
        initial = super().get_initial()
        patient = _query_id(self.request, "patient")
        if patient:
            initial["patient"] = patient
        room = _query_id(self.request, "room")
        if room:
            initial["room"] = room
        doctor = _query_id(self.request, "doctor")
        if doctor:
            initial["doctor"] = doctor
        duration = _parse_positive_int(self.request.GET.get("duration"))
        if duration:
            initial["duration"] = duration
        start_time = _parse_query_datetime(self.request.GET.get("start_time", ""))
        if start_time:
            initial["start_time"] = start_time
        return initial


class VisitListView(LoginRequiredMixin, SearchableListMixin, ListView):
    model = Visit
    template_name = "registryform/list_visits.html"
    context_object_name = "visits"
    paginate_by = 25
    ordering = ("start_time", "pk")
    search_fields = ["patient__first_name", "patient__last_name"]

    def get_queryset(self):
        qs = super().get_queryset().select_related("patient", "doctor", "room")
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
            Visit.objects.filter(start_time__gte=start, start_time__lt=end)
            .select_related("patient", "doctor", "room")
            .order_by("start_time", "pk")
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
            doctors=Doctor.objects.order_by("last_name", "first_name", "pk"),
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
        visit = get_object_or_404(Visit.objects.select_related("patient"), pk=pk)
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
                    "patient": f"{visit.patient.first_name} {visit.patient.last_name}",
                    "status": visit.get_status_display(),
                },
            )
        next_url = request.POST.get("next", "")
        if not url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            next_url = reverse("visit_today")
        return redirect(next_url)


class VisitEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = reverse_lazy("visit_list")
    success_message = _("Visit saved successfully.")


class VisitDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Visit
    template_name = "registryform/confirm_delete.html"
    success_url = reverse_lazy("visit_list")
    delete_success_message = _("Visit deleted successfully.")
