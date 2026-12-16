from datetime import timedelta

from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import (
    Count,
    Q,
    Sum,
)
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    TemplateView,
)

from ..models import (
    Admission,
    Bed,
    Bill,
    ClinicalMeasurement,
    Doctor,
    Patient,
    Visit,
    local_day_range,
)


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
        day_start, day_end = local_day_range(today)
        context.update(self._visits_today(day_start, day_end))
        context.update(self._admissions_and_beds(now))
        context.update(self._new_patients(today, day_start))
        context.update(self._unpaid_bills())
        context["recent_activity"] = self._recent_activity()
        return context

    def _visits_today(self, day_start, day_end):
        # One query for the whole day; "mine" is filtered in Python.
        visits = list(
            Visit.objects.filter(start_time__gte=day_start, start_time__lt=day_end)
            .select_related("patient", "doctor", "room")
            .order_by("start_time", "pk")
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
            .annotate(total=Sum(Bill.total_cost_expression()), count=Count("pk"))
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

        One query per model, plus one for the patients' names. A patient
        who has since been deleted from the admin shows without a name.
        """
        sources = [
            (Patient, _("Patient"), "patient_detail"),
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
                        "patient_id": row.id if model is Patient else row.patient_id,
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
        collapsed = collapsed[: self.activity_limit]
        patients = Patient.objects.in_bulk({item["patient_id"] for item in collapsed})
        for item in collapsed:
            patient = patients.get(item["patient_id"])
            item["patient_name"] = patient.full_name if patient else ""
        return collapsed
