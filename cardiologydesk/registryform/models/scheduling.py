from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from .common import _compute_admission_dates, _ensure_datetime, _format_local, created_by_field
from .patients import Patient
from .resources import Bed, Doctor, Room


class Visit(models.Model):
    STATUS_SCHEDULED = "scheduled"
    STATUS_CHECKED_IN = "checked_in"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_NO_SHOW = "no_show"
    STATUS_CHOICES = [
        (STATUS_SCHEDULED, _("Scheduled")),
        (STATUS_CHECKED_IN, _("Checked in")),
        (STATUS_IN_PROGRESS, _("In progress")),
        (STATUS_COMPLETED, _("Completed")),
        (STATUS_CANCELLED, _("Cancelled")),
        (STATUS_NO_SHOW, _("No-show")),
    ]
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

    patientnumber = models.ForeignKey(Patient, on_delete=models.CASCADE)
    details = EncryptedTextField(max_length=1000, null=True)
    creationdate = models.DateField(auto_now_add=True)
    visitdatetime = models.DateTimeField()
    duration = models.PositiveIntegerField(
        default=30, help_text=_("Duration in minutes")
    )
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        limit_choices_to={"room_type": "examination"},
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_SCHEDULED,
        verbose_name=_("Status"),
    )

    created_by = created_by_field()

    history = HistoricalRecords()

    def __str__(self):
        vdt = _ensure_datetime(self.visitdatetime)
        when = _format_local(vdt) if vdt else ""
        return (
            f"Visit {self.pk} for Patient {self.patientnumber.firstname} "
            f"{self.patientnumber.lastname} on {when}"
        )

    @property
    def end_time(self):
        vdt = _ensure_datetime(self.visitdatetime)
        if vdt and self.duration:
            return vdt + timedelta(minutes=self.duration)
        return None

    # Bootstrap badge style, calendar colour and calendar text colour per status.
    STATUS_STYLES = {
        STATUS_SCHEDULED: ("primary", "#1d4f91", "#ffffff"),
        STATUS_CHECKED_IN: ("info", "#0dcaf0", "#000000"),
        STATUS_IN_PROGRESS: ("warning", "#fd7e14", "#000000"),
        STATUS_COMPLETED: ("success", "#1f8a5b", "#ffffff"),
        STATUS_CANCELLED: ("secondary", "#dee2e6", "#495057"),
        STATUS_NO_SHOW: ("dark", "#6c757d", "#ffffff"),
    }

    @property
    def status_badge(self):
        return self.STATUS_STYLES.get(self.status, ("primary", "#1d4f91", "#ffffff"))[0]

    @property
    def status_color(self):
        return self.STATUS_STYLES.get(self.status, ("primary", "#1d4f91", "#ffffff"))[1]

    @property
    def status_text_color(self):
        return self.STATUS_STYLES.get(self.status, ("primary", "#1d4f91", "#ffffff"))[2]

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

    def set_status(self, new_status):
        """Move to ``new_status`` if the transition is allowed, then save.

        Reinstating a cancelled/no-show visit re-runs conflict detection,
        because its slot may have been booked in the meantime.
        """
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
        self.save()

    def clean(self):
        super().clean()
        vdt = _ensure_datetime(self.visitdatetime)
        if vdt and self.duration and self.room_id and self.is_active:
            end_time = vdt + timedelta(minutes=self.duration)
            exclude_id = None
            if self.pk:
                try:
                    exclude_id = self.encounter.pk
                except Encounter.DoesNotExist:
                    pass
            Encounter.raise_if_conflicts(
                exclude_encounter_id=exclude_id,
                field_aliases={"room": "room", "doctor": "doctor", "patient": "patientnumber"},
                room=self.room,
                start_time=vdt,
                end_time=end_time,
                doctor=self.doctor,
                patient=self.patientnumber,
            )

    def save(self, *args, **kwargs):
        if not self.duration:
            self.duration = 30
        if isinstance(self.visitdatetime, str):
            self.visitdatetime = parse_datetime(self.visitdatetime)
        super().save(*args, **kwargs)
        if self.room_id and self.visitdatetime:
            end_time = self.visitdatetime + timedelta(minutes=self.duration)
            Encounter.objects.update_or_create(
                visit=self,
                defaults={
                    "room": self.room,
                    "bed": None,
                    "patient": self.patientnumber,
                    "doctor": self.doctor,
                    "start_time": self.visitdatetime,
                    "end_time": end_time,
                    "encounter_type": "visit",
                },
            )


class Admission(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT)
    admission_date = models.DateTimeField()
    duration = models.PositiveIntegerField(
        default=12, help_text=_("Duration in hours")
    )
    discharge_date = models.DateTimeField(blank=True)
    reason = EncryptedTextField(max_length=1000, null=True)
    notes = EncryptedTextField(max_length=2000, null=True, blank=True)

    created_by = created_by_field()

    history = HistoricalRecords()

    def __str__(self):
        return f"Admission {self.pk} - {self.patient.firstname} {self.patient.lastname}"

    def clean(self):
        super().clean()
        self.discharge_date, self.duration = _compute_admission_dates(
            self.admission_date, self.discharge_date, self.duration
        )
        adm_date = _ensure_datetime(self.admission_date)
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
                field_aliases={"bed": "bed", "doctor": "doctor", "patient": "patient"},
                room=self.bed.room,
                bed=self.bed,
                start_time=adm_date,
                end_time=dis_date,
                doctor=self.doctor,
                patient=self.patient,
            )

    def save(self, *args, **kwargs):
        if isinstance(self.admission_date, str):
            self.admission_date = parse_datetime(self.admission_date)
        if isinstance(self.discharge_date, str):
            self.discharge_date = parse_datetime(self.discharge_date)

        self.discharge_date, self.duration = _compute_admission_dates(
            self.admission_date, self.discharge_date, self.duration
        )
        super().save(*args, **kwargs)
        if self.bed_id and self.admission_date and self.discharge_date:
            Encounter.objects.update_or_create(
                admission=self,
                defaults={
                    "room": self.bed.room,
                    "bed": self.bed,
                    "patient": self.patient,
                    "doctor": self.doctor,
                    "start_time": self.admission_date,
                    "end_time": self.discharge_date,
                    "encounter_type": "admission",
                },
            )


class Encounter(models.Model):
    ENCOUNTER_TYPE_CHOICES = [
        ("visit", _("Visit")),
        ("admission", _("Admission")),
    ]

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

        # 1. Examination room conflict
        if room and room.room_type == "examination":
            room_conflict = base_qs.filter(room=room).first()
            if room_conflict:
                conflicts["room"] = _(
                    "Room '%(room)s' is already booked from %(start)s to %(end)s."
                ) % {
                    "room": room.name,
                    "start": _format_local(room_conflict.start_time),
                    "end": _format_local(room_conflict.end_time, "%H:%M"),
                }

        # 2. Ward bed conflict
        if bed:
            bed_conflict = base_qs.filter(bed=bed).first()
            if bed_conflict:
                conflicts["bed"] = _(
                    "Bed '%(bed)s' is already occupied from %(start)s to %(end)s."
                ) % {
                    "bed": bed.label,
                    "start": _format_local(bed_conflict.start_time),
                    "end": _format_local(bed_conflict.end_time, "%H:%M"),
                }

        # 3. Doctor conflict
        if doctor:
            doctor_conflict = base_qs.filter(doctor=doctor).first()
            if doctor_conflict:
                conflicts["doctor"] = _(
                    "Dr. %(doctor)s already has an encounter scheduled from %(start)s to %(end)s."
                ) % {
                    "doctor": f"{doctor.firstname} {doctor.lastname}",
                    "start": _format_local(doctor_conflict.start_time),
                    "end": _format_local(doctor_conflict.end_time, "%H:%M"),
                }

        # 4. Patient conflict
        if patient:
            patient_conflict = base_qs.filter(patient=patient).first()
            if patient_conflict:
                conflicts["patient"] = _(
                    "Patient '%(patient)s' already has an encounter scheduled from %(start)s to %(end)s."
                ) % {
                    "patient": f"{patient.firstname} {patient.lastname}",
                    "start": _format_local(patient_conflict.start_time),
                    "end": _format_local(patient_conflict.end_time, "%H:%M"),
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
