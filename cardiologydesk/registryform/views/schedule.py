from datetime import time, timedelta

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import (
    TemplateView,
)

from ..models import (
    Doctor,
    Encounter,
    Room,
    Visit,
)

# Shading for a single doctor's calendar (#67).
OFF_HOURS_COLOR = "#adb5bd"
LEAVE_COLOR = "#f1aeb5"

from .params import _parse_positive_int, _parse_query_datetime


def _calendar_wall_time(value):
    """Local wall-clock ISO string without offset, for FullCalendar's UTC 'floating' mode."""
    return timezone.localtime(value).replace(tzinfo=None).isoformat()


def _admission_day_span(encounter):
    """All-day (start, end) dates for an admission bar: end is exclusive, as FullCalendar expects."""
    start = timezone.localtime(encounter.start_time)
    end = timezone.localtime(encounter.end_time)
    last_day = end.date() if end.time() != time.min else end.date() - timedelta(days=1)
    return start.date().isoformat(), (max(last_day, start.date()) + timedelta(days=1)).isoformat()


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
    patient_name = encounter.patient.full_name
    type_label = str(encounter.get_encounter_type_display())
    if encounter.visit_id:
        edit_url = reverse("visit_edit", args=[encounter.visit_id])
    elif encounter.admission_id:
        edit_url = reverse("admission_edit", args=[encounter.admission_id])
    else:
        edit_url = ""
    title = f"{patient_name} ({type_label})"
    start = _calendar_wall_time(encounter.start_time)
    end = _calendar_wall_time(encounter.end_time)
    all_day = False
    if encounter.admission_id:
        # Admissions are drawn as bars in the all-day row, so a stay of
        # several days doesn't squeeze that week's visits.
        all_day = True
        start, end = _admission_day_span(encounter)
        if encounter.bed:
            title = f"{title} · {encounter.bed.label}"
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
        "start": start,
        "end": end,
        "allDay": all_day,
        "color": color,
        "textColor": text_color,
        "classNames": class_names,
        "extendedProps": {
            "patient_id": encounter.patient_id,
            "doctor": encounter.doctor.full_name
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


def _doctor_from_resource(resource):
    kind, sep, pk = resource.partition(":")
    pk = _parse_positive_int(pk) if sep and kind == "doctor" else None
    return Doctor.objects.filter(pk=pk).first() if pk else None


def _availability_events(doctor, start, end):
    """Background events for one doctor (#67): off-hours shaded, leave marked.

    Working hours are sent as one "inverse-background" group, so FullCalendar
    shades everything outside them. A doctor with no hours gets no shading.
    """
    if not (start and end):
        return []
    first_day = timezone.localtime(start).date()
    # The range end is exclusive: a week ending at Monday 00:00 stops on Sunday.
    last_day = (timezone.localtime(end) - timedelta(microseconds=1)).date()
    days = [first_day + timedelta(days=n) for n in range((last_day - first_day).days + 1)]
    events = []
    hours = list(doctor.working_hours.all())
    for day in days:
        for block in hours:
            if block.weekday == day.weekday():
                events.append({
                    "groupId": "working-hours",
                    "start": f"{day.isoformat()}T{block.start:%H:%M:%S}",
                    "end": f"{day.isoformat()}T{block.end:%H:%M:%S}",
                    "display": "inverse-background",
                    "color": OFF_HOURS_COLOR,
                })
    for leave in doctor.leaves.filter(start_date__lte=last_day, end_date__gte=first_day):
        title = _("On leave")
        events.append({
            "title": f"{title}: {leave.reason}" if leave.reason else title,
            "start": leave.start_date.isoformat(),
            "end": (leave.end_date + timedelta(days=1)).isoformat(),
            "allDay": True,
            "display": "background",
            "color": LEAVE_COLOR,
        })
    return events


class ScheduleView(LoginRequiredMixin, TemplateView):
    template_name = "registryform/schedule.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["rooms"] = Room.objects.examination()
        context["doctors"] = Doctor.objects.order_by("last_name", "first_name", "pk")
        context["initial_date"] = self.request.GET.get("date", "")
        context["time_zone"] = settings.TIME_ZONE
        context["off_hours_color"] = OFF_HOURS_COLOR
        context["leave_color"] = LEAVE_COLOR
        context["visit_statuses"] = [
            (label, Visit.STATUS_STYLES[value].color)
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
        doctor = _doctor_from_resource(resource)
        if doctor:
            events += _availability_events(doctor, start, end)
        return JsonResponse(events, safe=False)
