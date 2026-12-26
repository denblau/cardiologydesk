from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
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
    VisitForm,
)
from ..models import (
    Doctor,
    Recall,
    Room,
    Visit,
    local_day_range,
)
from .mixins import (
    CreatedByMixin,
    DateRangeFilterMixin,
    InitialFromQueryMixin,
    PatientDatalistMixin,
    ProtectedDeleteMixin,
    SearchableListMixin,
)
from .params import (
    _next_url,
    _parse_positive_int,
    _parse_query_date,
    _parse_query_datetime,
    _query_id,
)


class VisitCreateView(
    LoginRequiredMixin, CreatedByMixin, PatientDatalistMixin, InitialFromQueryMixin,
    SuccessMessageMixin, CreateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = reverse_lazy("visit_list")
    success_message = _("Visit saved successfully.")

    initial_from_query = {
        "patient": _parse_positive_int, "room": _parse_positive_int,
        "doctor": _parse_positive_int, "duration": _parse_positive_int,
        "start_time": _parse_query_datetime,
    }

    def get(self, request, *args, **kwargs):
        if "recall" in request.GET and not self.find_recall():
            self.object = None
            return self.unavailable_recall()
        return super().get(request, *args, **kwargs)

    def find_recall(self, *, lock=False):
        pk = _query_id(self.request, "recall")
        if lock:
            Recall.objects.filter(pk=pk).select_for_update().only("pk").first()
        return Recall.objects.needing_booking().select_related("note__visit").filter(pk=pk).first()

    def unavailable_recall(self):
        return self.render_to_response(self.get_context_data(recall_unavailable=True), status=409)

    def form_valid(self, form):
        if "recall" not in self.request.GET:
            return super().form_valid(form)
        try:
            with transaction.atomic():
                recall = self.find_recall(lock=True)
                if recall is None:
                    return self.unavailable_recall()
                if form.instance.patient_id != recall.note.visit.patient_id:
                    form.add_error(None, _("A follow-up booking must stay with the original patient."))
                    return self.form_invalid(form)
                form.instance.recall = recall
                return super().form_valid(form)
        except IntegrityError:
            if self.find_recall() is not None:
                raise
            return self.unavailable_recall()

    def get_initial(self):
        initial = super().get_initial()
        if "recall" in self.request.GET:
            recall = self.find_recall()
            if recall:
                initial["patient"] = recall.note.visit.patient_id
        return initial


class VisitListView(LoginRequiredMixin, DateRangeFilterMixin, SearchableListMixin, ListView):
    model = Visit
    template_name = "registryform/list_visits.html"
    context_object_name = "visits"
    paginate_by = 25
    ordering = ("-start_time", "-pk")
    date_range_field = "start_time"
    search_fields = ["patient__first_name", "patient__last_name"]

    def get_queryset(self):
        qs = super().get_queryset().select_related("patient", "doctor", "room", "note")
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
        start, end = local_day_range(day)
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
            rooms=Room.objects.examination(),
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
            visit.set_status(new_status, actor=request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(
                request,
                _("%(patient)s: %(status)s.")
                % {
                    "patient": visit.patient.full_name,
                    "status": visit.get_status_display(),
                },
            )
        return redirect(_next_url(request, reverse("visit_today")))


class VisitEditView(
    LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView
):
    model = Visit
    form_class = VisitForm
    template_name = "registryform/visit_form.html"
    success_url = reverse_lazy("visit_list")
    success_message = _("Visit saved successfully.")

    def form_valid(self, form):
        # The status may have changed since this request loaded the visit.
        with transaction.atomic():
            current = Visit.objects.select_for_update().only("status").get(pk=self.object.pk)
            form.instance.status = current.status
            try:
                form.instance.clean()
            except ValidationError as exc:
                form.add_error(None, ValidationError(exc.messages))
                return self.form_invalid(form)
            return super().form_valid(form)


class VisitDeleteView(LoginRequiredMixin, ProtectedDeleteMixin, DeleteView):
    model = Visit
    template_name = "registryform/confirm_delete.html"
    success_url = reverse_lazy("visit_list")
    delete_success_message = _("Visit deleted successfully.")

    def form_valid(self, form):
        if self.object.investigations.exists():
            messages.error(self.request, _("A visit with investigations cannot be deleted. Cancel the visit instead."))
            return redirect(self.request.path)
        return super().form_valid(form)
