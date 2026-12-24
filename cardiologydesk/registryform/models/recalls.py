from datetime import datetime

from django.db import models
from django.db.models import Exists, OuterRef, Q, Subquery
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from .common import created_by_field, local_day_range
from .scheduling import Visit


class RecallQuerySet(models.QuerySet):
    def outstanding(self):
        return self.filter(state=Recall.State.OPEN, note__visit__patient__is_archived=False)

    def needing_booking(self):
        return self.outstanding().filter(~Exists(_active_bookings()))

    def needing_review(self):
        """Also recalls whose only booking is past and still marked scheduled.

        `stale_booking_id` is that visit, which staff must update before rebooking.
        """
        today_start = local_day_range(timezone.localdate())[0]
        stale = Q(status=Visit.STATUS_SCHEDULED, start_time__lt=today_start)
        return (
            self.outstanding()
            .filter(~Exists(_active_bookings().exclude(stale)))
            .annotate(stale_booking_id=Subquery(_active_bookings().filter(stale).values("pk")[:1]))
        )


def _active_bookings():
    return Visit.objects.filter(recall_id=OuterRef("pk")).exclude(status__in=Visit.INACTIVE_STATUSES)


class Recall(models.Model):
    """One revision of a follow-up recommendation; booking status lives on Visit."""

    class State(models.TextChoices):
        OPEN = "open", _("Open")
        COMPLETED = "completed", _("Completed")
        DECLINED = "declined", _("Patient declined")
        SUPERSEDED = "superseded", _("Superseded")

    note = models.ForeignKey("VisitNote", on_delete=models.CASCADE, related_name="recalls")
    due_on = models.DateField(db_index=True)
    state = models.CharField(max_length=12, choices=State.choices, default=State.OPEN)
    created_by = created_by_field()
    resolved_at = models.DateTimeField(null=True, editable=False)
    resolved_by = created_by_field()
    # Only a completion recorded by the booking's own status can be undone by it.
    completed_by_visit = models.BooleanField(default=False, editable=False)
    history = HistoricalRecords()
    objects = RecallQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["note"], condition=Q(state="open"), name="one_open_recall_per_note"),
        ]

    def __str__(self):
        return f"Recall {self.pk} ({self.due_on})"

    @property
    def booking_url(self):
        visit = self.note.visit
        day = max(self.due_on, timezone.localdate())
        start = datetime.combine(day, timezone.localtime(visit.start_time).time())
        params = {"recall": self.pk, "patient": visit.patient_id, "start_time": start.isoformat(timespec="minutes")}
        if visit.doctor_id:
            params["doctor"] = visit.doctor_id
        if visit.room_id:
            params["room"] = visit.room_id
        return f"{reverse('visit_new')}?{urlencode(params)}"

    def resolve(self, state, actor, *, by_visit=False):
        self.state = state
        self.resolved_at = timezone.now() if state != self.State.OPEN else None
        self.resolved_by = actor if self.resolved_at else None
        self.completed_by_visit = by_visit
        self._history_user = actor
        self.save(update_fields=["state", "resolved_at", "resolved_by", "completed_by_visit"])

    def sync_booking_status(self, old_status, new_status, actor):
        if new_status == Visit.STATUS_COMPLETED and self.state == self.State.OPEN:
            self.resolve(self.State.COMPLETED, actor, by_visit=True)
        elif (
            old_status == Visit.STATUS_COMPLETED and self.completed_by_visit
            # A newer date replaces this one, so don't bring the old recall back.
            and not Recall.objects.filter(note_id=self.note_id, pk__gt=self.pk).exists()
        ):
            self.resolve(self.State.OPEN, actor)

    @classmethod
    def sync_for_note(cls, note, due_on, actor):
        """Call only when the note's date changed, holding the source visit lock."""
        # Closed recalls are kept as they are: they record who closed them and when.
        current = cls.objects.select_for_update().filter(note=note, state=cls.State.OPEN).first()
        if current:
            current.resolve(cls.State.SUPERSEDED, actor)
        if due_on:
            recall = cls(note=note, due_on=due_on, created_by=actor)
            recall._history_user = actor
            recall.save()
