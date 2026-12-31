from datetime import timedelta
from typing import NamedTuple

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from .common import (
    ADMISSION_DEFAULT_DURATION,
    VISIT_DEFAULT_DURATION,
    _format_end,
    _format_local,
    compute_admission_dates,
    created_by_field,
)
from .patients import Patient
from .resources import Bed, Doctor, Room, doctor_unavailable_reason

ARCHIVED_PATIENT_MESSAGE = _(
    "This patient is archived. Restore the patient before booking a visit or admission."
)


def validate_patient_bookable(booking):
    """Archived patients can't get new visits or admissions (#52).

    Editing an existing booking for the same patient stays allowed, so past
    records of an archived patient can still be corrected.
    """
    if not booking.patient_id:
        return
    unchanged = (
        booking.pk
        and type(booking).objects.filter(pk=booking.pk, patient_id=booking.patient_id).exists()
    )
    if not unchanged and Patient.objects.filter(pk=booking.patient_id, is_archived=True).exists():
        raise ValidationError({"patient": ARCHIVED_PATIENT_MESSAGE})


class StatusStyle(NamedTuple):
    badge: str
    color: str
    text_color: str


class Visit(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", _("Scheduled")
        CHECKED_IN = "checked_in", _("Checked in")
        IN_PROGRESS = "in_progress", _("In progress")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        NO_SHOW = "no_show", _("No-show")

    STATUS_SCHEDULED = Status.SCHEDULED
    STATUS_CHECKED_IN = Status.CHECKED_IN
    STATUS_IN_PROGRESS = Status.IN_PROGRESS
    STATUS_COMPLETED = Status.COMPLETED
    STATUS_CANCELLED = Status.CANCELLED
    STATUS_NO_SHOW = Status.NO_SHOW
    STATUS_CHOICES = Status.choices
    # Visits in these states don't occupy their slot (#66): they are left out
    # of conflict checks but stay in the records and the calendar.
    INACTIVE_STATUSES = (STATUS_CANCELLED, STATUS_NO_SHOW)
    # Allowed status changes. The backward steps undo a mis-click (e.g. a
    # late patient marked no-show); reinstating re-checks for conflicts.
    TRANSITIONS = {
        STATUS_SCHEDULED: (STATUS_CHECKED_IN, STATUS_CANCELLED, STATUS_NO_SHOW),
        STATUS_CHECKED_IN: (STATUS_IN_PROGRESS, STATUS_SCHEDULED, STATUS_CANCELLED),
        STATUS_IN_PROGRESS: (STATUS_COMPLETED, STATUS_CHECKED_IN),
        STATUS_COMPLETED: (STATUS_IN_PROGRESS,),
        STATUS_CANCELLED: (STATUS_SCHEDULED,),
        STATUS_NO_SHOW: (STATUS_SCHEDULED,),
    }

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    # The reason for the visit, written when booking. It is the first section
    # of the consultation notes (#62); the other sections are on VisitNote.
    reason = EncryptedTextField(
        max_length=1000, null=True, blank=True, verbose_name=_("Reason for visit")
    )
    created_at = models.DateField(auto_now_add=True)
    start_time = models.DateTimeField()
    duration = models.PositiveIntegerField(
        default=VISIT_DEFAULT_DURATION,
        validators=[MinValueValidator(1)],
        help_text=_("Duration in minutes"),
    )
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        limit_choices_to={"room_type": Room.RoomType.EXAMINATION},
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_SCHEDULED,
        verbose_name=_("Status"),
    )

    created_by = created_by_field()

    recall = models.ForeignKey("Recall", null=True, on_delete=models.SET_NULL, editable=False, related_name="bookings")

    history = HistoricalRecords()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["recall"], condition=~models.Q(status__in=("cancelled", "no_show")),
                name="one_active_booking_per_recall",
            ),
        ]

    def __str__(self):
        vdt = self.start_time
        when = _format_local(vdt) if vdt else ""
        return (
            f"Visit {self.pk} for Patient {self.patient.full_name} on {when}"
        )

    @property
    def end_time(self):
        vdt = self.start_time
        if vdt and self.duration:
            return vdt + timedelta(minutes=self.duration)
        return None

    # Bootstrap badge style, calendar colour and calendar text colour per status.
    STATUS_STYLES = {
        STATUS_SCHEDULED: StatusStyle("primary", "#1d4f91", "#ffffff"),
        STATUS_CHECKED_IN: StatusStyle("info", "#0dcaf0", "#000000"),
        STATUS_IN_PROGRESS: StatusStyle("warning", "#fd7e14", "#000000"),
        STATUS_COMPLETED: StatusStyle("success", "#1f8a5b", "#ffffff"),
        STATUS_CANCELLED: StatusStyle("secondary", "#dee2e6", "#495057"),
        STATUS_NO_SHOW: StatusStyle("dark", "#6c757d", "#ffffff"),
    }

    @property
    def status_style(self):
        return self.STATUS_STYLES.get(self.status, self.STATUS_STYLES[self.STATUS_SCHEDULED])

    @property
    def status_badge(self):
        return self.status_style.badge

    @property
    def status_color(self):
        return self.status_style.color

    @property
    def status_text_color(self):
        return self.status_style.text_color

    @property
    def is_active(self):
        """False for cancelled/no-show visits, which free their slot."""
        return self.status not in self.INACTIVE_STATUSES

    @property
    def next_statuses(self):
        return self.TRANSITIONS.get(self.status, ())

    # Button label and Bootstrap style for each (from, to) transition.
    _ACTIONS = {
        (STATUS_SCHEDULED, STATUS_CHECKED_IN): (_("Check in"), "primary"),
        (STATUS_SCHEDULED, STATUS_CANCELLED): (_("Cancel visit"), "danger"),
        (STATUS_SCHEDULED, STATUS_NO_SHOW): (_("No-show"), "secondary"),
        (STATUS_CHECKED_IN, STATUS_IN_PROGRESS): (_("Start"), "primary"),
        (STATUS_CHECKED_IN, STATUS_SCHEDULED): (_("Undo check-in"), "secondary"),
        (STATUS_CHECKED_IN, STATUS_CANCELLED): (_("Cancel visit"), "danger"),
        (STATUS_IN_PROGRESS, STATUS_COMPLETED): (_("Complete"), "success"),
        (STATUS_IN_PROGRESS, STATUS_CHECKED_IN): (_("Back to checked in"), "secondary"),
        (STATUS_COMPLETED, STATUS_IN_PROGRESS): (_("Reopen"), "secondary"),
        (STATUS_CANCELLED, STATUS_SCHEDULED): (_("Reinstate"), "secondary"),
        (STATUS_NO_SHOW, STATUS_SCHEDULED): (_("Reinstate"), "secondary"),
    }

    @property
    def status_actions(self):
        """[(target_status, label, style)] for the buttons shown in the UI."""
        return [
            (target, *self._ACTIONS[(self.status, target)])
            for target in self.next_statuses
        ]

    # Forward steps of the reception workflow, shown as a one-tap button on
    # the Today page; everything else goes in the row's action menu.
    _PRIMARY_ACTION_STYLES = ("primary", "success")

    @property
    def primary_status_action(self):
        """The next workflow step (Check in, Start, Complete), or None."""
        actions = self.status_actions
        if actions and actions[0][2] in self._PRIMARY_ACTION_STYLES:
            return actions[0]
        return None

    @property
    def other_status_actions(self):
        """The remaining status changes, destructive ones (e.g. Cancel) last."""
        primary = self.primary_status_action
        rest = [a for a in self.status_actions if a != primary]
        return sorted(rest, key=lambda action: action[2] == "danger")

    def set_status(self, new_status, *, actor=None):
        """Move to ``new_status`` if the transition is allowed, then save.

        Reinstating a cancelled/no-show visit re-runs conflict detection,
        because its slot may have been booked in the meantime.
        """
        if self.recall_id:
            from .recalls import Recall

            with transaction.atomic():
                recall = Recall.objects.select_for_update().get(pk=self.recall_id)
                locked = type(self).objects.select_for_update().get(pk=self.pk)
                if actor is not None:
                    locked._history_user = actor
                old_status = locked.status
                locked._set_status(new_status)
                recall.sync_booking_status(old_status, new_status, actor)
                self.status = locked.status
        else:
            self._set_status(new_status)

    def _set_status(self, new_status):
        if new_status not in self.next_statuses:
            raise ValidationError(
                _("A visit cannot go from %(old)s to %(new)s.")
                % {
                    "old": self.get_status_display(),
                    "new": dict(self.STATUS_CHOICES).get(new_status, new_status),
                }
            )
        reinstating = not self.is_active
        self.status = new_status
        if reinstating and self.is_active:
            self.clean()
        self.save(update_fields=["status"])

    def clean(self):
        super().clean()
        validate_patient_bookable(self)
        if self.recall_id:
            if self.patient_id != self.recall.note.visit.patient_id:
                raise ValidationError(_("A follow-up booking must stay with the original patient."))
            others = self.recall.bookings.exclude(pk=self.pk).exclude(status__in=self.INACTIVE_STATUSES)
            if self.is_active and others.exists():
                raise ValidationError(_("This follow-up already has a booking."))
        if self.pk and type(self).objects.filter(pk=self.pk, note__recalls__isnull=False).exclude(
            patient_id=self.patient_id,
        ).exists():
            raise ValidationError(_("A follow-up booking must stay with the original patient."))
        if self.pk and type(self).objects.filter(pk=self.pk, investigations__isnull=False).exclude(
            patient_id=self.patient_id,
        ).exists():
            raise ValidationError(_("A visit with investigations must stay with the original patient."))
        vdt = self.start_time
        if vdt and self.duration and self.room_id and self.is_active:
            end_time = vdt + timedelta(minutes=self.duration)
            exclude_id = None
            if self.pk:
                try:
                    exclude_id = self.encounter.pk
                except Encounter.DoesNotExist:
                    pass
            self._check_doctor_available(end_time)
            Encounter.raise_if_conflicts(
                exclude_encounter_id=exclude_id,
                field_aliases={"room": "room", "doctor": "doctor", "patient": "patient"},
                room=self.room,
                start_time=vdt,
                end_time=end_time,
                doctor=self.doctor,
                patient=self.patient,
            )

    def _check_doctor_available(self, end_time):
        """Reject a visit outside the doctor's hours or during their leave (#67).

        Only new visits and visits moved to another doctor or time are
        checked, so an existing visit can still be edited after the
        doctor's hours change.
        """
        if not self.doctor_id:
            return
        if self.pk:
            before = (
                Visit.objects.filter(pk=self.pk)
                .values_list("doctor_id", "start_time", "duration")
                .first()
            )
            if before == (self.doctor_id, self.start_time, self.duration):
                return
        reason = doctor_unavailable_reason(self.doctor, self.start_time, end_time)
        if reason:
            raise ValidationError(reason)

    def save(self, *args, **kwargs):
        if not self.duration:
            self.duration = VISIT_DEFAULT_DURATION
        end_time = (
            self.start_time + timedelta(minutes=self.duration)
            if self.room_id and self.start_time else None
        )
        super().save(*args, **kwargs)
        # A partial save may hold stale times: leave the encounter alone unless it changes them.
        update_fields = kwargs.get("update_fields")
        reschedules = update_fields is None or not set(update_fields).isdisjoint(
            ("patient", "doctor", "room", "start_time", "duration")
        )
        if end_time and reschedules:
            sync_encounter(self, room=self.room, bed=None, start_time=self.start_time,
                           end_time=end_time, encounter_type=Encounter.Type.VISIT)


class Admission(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT)
    admission_date = models.DateTimeField()
    duration = models.PositiveIntegerField(
        default=ADMISSION_DEFAULT_DURATION, help_text=_("Duration in hours")
    )
    discharge_date = models.DateTimeField(blank=True)
    reason = EncryptedTextField(max_length=1000, null=True, blank=True)
    notes = EncryptedTextField(max_length=2000, null=True, blank=True)

    created_by = created_by_field()

    history = HistoricalRecords()

    def __str__(self):
        return f"Admission {self.pk} - {self.patient.full_name}"

    @property
    def is_current(self):
        """The patient is in the ward right now."""
        now = timezone.now()
        return bool(self.admission_date and self.discharge_date) and (
            self.admission_date <= now < self.discharge_date
        )

    def discharge(self, when=None):
        """Discharge a patient who is in the ward now, ending the stay at `when`."""
        when = (when or timezone.now()).replace(second=0, microsecond=0)
        if not (self.admission_date < when < self.discharge_date):
            raise ValidationError(_("Only a patient who is in the ward now can be discharged."))
        self.discharge_date = when
        self.duration = None  # recomputed from the new discharge date
        self.save()

    def clean(self):
        super().clean()
        validate_patient_bookable(self)
        self.discharge_date, self.duration = compute_admission_dates(
            self.admission_date, self.discharge_date, self.duration
        )
        adm_date = self.admission_date
        dis_date = self.discharge_date
        if dis_date and adm_date and dis_date <= adm_date:
            raise ValidationError(
                {"discharge_date": _("Discharge date must be after admission date.")}
            )

        if self.bed_id and dis_date:
            exclude_id = None
            if self.pk:
                try:
                    exclude_id = self.encounter.pk
                except Encounter.DoesNotExist:
                    pass
            Encounter.raise_if_conflicts(
                exclude_encounter_id=exclude_id,
                field_aliases={"bed": "bed", "patient": "patient"},
                room=self.bed.room,
                bed=self.bed,
                start_time=adm_date,
                end_time=dis_date,
                patient=self.patient,
            )

    def save(self, *args, **kwargs):
        self.discharge_date, self.duration = compute_admission_dates(
            self.admission_date, self.discharge_date, self.duration
        )
        super().save(*args, **kwargs)
        if self.bed_id and self.admission_date and self.discharge_date:
            sync_encounter(self, room=self.bed.room, bed=self.bed,
                           start_time=self.admission_date, end_time=self.discharge_date,
                           encounter_type=Encounter.Type.ADMISSION)


class Encounter(models.Model):
    class Type(models.TextChoices):
        VISIT = "visit", _("Visit")
        ADMISSION = "admission", _("Admission")

    ENCOUNTER_TYPE_CHOICES = Type.choices

    room = models.ForeignKey(
        Room, on_delete=models.CASCADE, related_name="encounters"
    )
    bed = models.ForeignKey(
        Bed,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="encounters",
    )
    patient = models.ForeignKey(
        Patient, on_delete=models.CASCADE, related_name="encounters"
    )
    doctor = models.ForeignKey(
        Doctor,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="encounters",
    )
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    encounter_type = models.CharField(max_length=20, choices=ENCOUNTER_TYPE_CHOICES)

    visit = models.OneToOneField(
        Visit,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="encounter",
    )
    admission = models.OneToOneField(
        Admission,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="encounter",
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["start_time", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_time__lt=models.F("end_time")),
                name="encounter_start_before_end",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(visit__isnull=False) & models.Q(admission__isnull=True))
                    | (models.Q(visit__isnull=True) & models.Q(admission__isnull=False))
                ),
                name="encounter_requires_single_source",
            ),
        ]

    def __str__(self):
        type_display = self.get_encounter_type_display()
        return (
            f"{type_display} - {self.patient} in {self.room} "
            f"({_format_local(self.start_time)} to {_format_local(self.end_time, '%H:%M')})"
        )

    @classmethod
    def check_conflicts(
        cls,
        room,
        start_time,
        end_time,
        bed=None,
        doctor=None,
        patient=None,
        exclude_encounter_id=None,
    ):
        """
        Check for scheduling conflicts for the given time slot and resources.
        Returns a dict mapping conflicting field/resource names to error messages.
        """
        if not start_time or not end_time or start_time >= end_time:
            return {}

        conflicts = {}
        base_qs = cls.objects.filter(
            start_time__lt=end_time, end_time__gt=start_time
        )
        if exclude_encounter_id:
            base_qs = base_qs.exclude(pk=exclude_encounter_id)
        # Cancelled and no-show visits free their slot (#66). Admissions have
        # no visit, so they are never excluded here.
        base_qs = base_qs.exclude(visit__status__in=Visit.INACTIVE_STATUSES)

        resources = (
            ("room", room if room and room.room_type == Room.RoomType.EXAMINATION else None,
             room.name if room else None,
             _("Room '%(room)s' is already booked from %(start)s to %(end)s.")),
            ("bed", bed, bed.label if bed else None,
             _("Bed '%(bed)s' is already occupied from %(start)s to %(end)s.")),
            ("doctor", doctor, doctor.full_name if doctor else None,
             _("Dr. %(doctor)s already has an encounter scheduled from %(start)s to %(end)s.")),
            ("patient", patient, patient.full_name if patient else None,
             _("Patient '%(patient)s' already has an encounter scheduled from %(start)s to %(end)s.")),
        )
        for key, resource, name, message in resources:
            if resource:
                qs = base_qs
                if key == "doctor":
                    # A doctor caring for an inpatient still sees outpatients:
                    # only other visits make the doctor busy, never admissions.
                    qs = qs.filter(encounter_type=cls.Type.VISIT)
                conflict = qs.filter(**{key: resource}).first()
                if conflict:
                    conflicts[key] = message % {
                        key: name,
                        "start": _format_local(conflict.start_time),
                        "end": _format_end(conflict.start_time, conflict.end_time),
                    }

        return conflicts

    @classmethod
    def raise_if_conflicts(cls, *, exclude_encounter_id=None, field_aliases=None, **conflict_kwargs):
        conflicts = cls.check_conflicts(**conflict_kwargs, exclude_encounter_id=exclude_encounter_id)
        if conflicts:
            errors = {}
            for key, alias in (field_aliases or {}).items():
                if key in conflicts:
                    errors[alias] = conflicts[key]
            raise ValidationError(errors)


def sync_encounter(source, *, room, bed, start_time, end_time, encounter_type):
    Encounter.objects.update_or_create(
        **{encounter_type: source},
        defaults={
            "room": room,
            "bed": bed,
            "patient": source.patient,
            "doctor": source.doctor,
            "start_time": start_time,
            "end_time": end_time,
            "encounter_type": encounter_type,
        },
    )
