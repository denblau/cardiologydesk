from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedDateField,
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords


def created_by_field():
    """Who created the record (#69). Attribution only, not permissions.

    Points at the user account, not a Doctor: receptionists without a Doctor
    record also book visits and admissions.
    """
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
        verbose_name=_("Created by"),
    )


def _ensure_datetime(val):
    if isinstance(val, str):
        return parse_datetime(val)
    return val


def _format_local(value, fmt="%Y-%m-%d %H:%M"):
    """Format a datetime in the configured local time zone (settings.TIME_ZONE)."""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime(fmt)


def _compute_admission_dates(admission_date, discharge_date, duration, default_hours=12):
    """Return (discharge_date, duration) with one auto-computed from the other if missing."""
    if not admission_date:
        return discharge_date, duration
    adm = _ensure_datetime(admission_date)
    dis = _ensure_datetime(discharge_date) if discharge_date else None
    if not adm:
        return discharge_date, duration
    if dis and not duration:
        duration = max(1, round((dis - adm).total_seconds() / 3600))
    elif duration and not dis:
        dis = adm + timedelta(hours=duration)
    elif not dis and not duration:
        duration = default_hours
        dis = adm + timedelta(hours=default_hours)
    return dis, duration


class Patient(models.Model):
    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    medicalhistory = EncryptedTextField(max_length=1000, null=True)
    dateofbirth = EncryptedDateField(null=True)
    registration_date = models.DateTimeField(default=timezone.now)

    history = HistoricalRecords()

    def __str__(self):
        return f"Patient {self.pk}  - {self.firstname} {self.lastname}"

    @property
    def computed_age(self):
        """Compute age in years from `dateofbirth` on demand.

        Returns int or None if `dateofbirth` is not set.
        """
        dob = self.dateofbirth
        if not dob:
            return None
        today = date.today()
        if hasattr(dob, "date"):
            dob = dob.date()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


class Doctor(models.Model):
    CATEGORY_CHOICES = [("General", _("General")), ("Cardiologist", _("Cardiologist"))]

    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    specialization = models.CharField(
        max_length=100, null=True, choices=CATEGORY_CHOICES, default="General"
    )
    # Optional: doctors without a login, and accounts that aren't doctors
    # (e.g. receptionists), are both valid (#69).
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctor_profile",
        verbose_name=_("User account"),
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"Dr. {self.firstname} {self.lastname}"


class Room(models.Model):
    ROOM_TYPE_CHOICES = [
        ("examination", _("Examination")),
        ("ward", _("Ward")),
    ]

    name = models.CharField(max_length=100)
    location = models.CharField(max_length=200, null=True, blank=True)
    room_type = models.CharField(
        max_length=20, choices=ROOM_TYPE_CHOICES, default="examination"
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"{self.room_type} {self.name}"


class Bed(models.Model):
    label = models.CharField(max_length=100)
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        limit_choices_to={"room_type": "ward"},
        related_name="beds",
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"{self.label} ({self.room.name})"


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


class ConsultationCode(models.Model):
    code = models.CharField(max_length=50, unique=True)
    description = models.CharField(max_length=255)
    fixed_cost = models.DecimalField(max_digits=10, decimal_places=2)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.description}"


def PROTECT_FINALIZED_BILLS(collector, field, sub_objs, using):
    """``on_delete`` for Bill FKs: cascade unpaid bills, protect the rest.

    Paid and cancelled bills are financial records with an invoice number,
    so deleting their patient, visit or admission is refused (#68). Raises
    ``ProtectedError``, which the admin and delete views report cleanly.
    """
    finalized = [bill for bill in sub_objs if bill.status != Bill.STATUS_UNPAID]
    if finalized:
        raise models.ProtectedError(
            _(
                "Cannot delete this record because it has paid or cancelled bills. "
                "Bills with an invoice number must be kept."
            ),
            finalized,
        )
    models.CASCADE(collector, field, sub_objs, using)


class InvoiceCounter(models.Model):
    """Monotonic counter for invoice numbers.

    Kept separate from ``Bill`` so numbers are never reused, even when bills
    are deleted (e.g. via a cascading visit/admission delete).
    """

    name = models.CharField(max_length=50, unique=True)
    last_value = models.PositiveIntegerField(default=0)

    history = HistoricalRecords()

    def __str__(self):
        return f"{self.name}: {self.last_value}"

    @classmethod
    def next_value(cls, name="invoice"):
        """Return the next number. Call inside a transaction."""
        counter, _created = cls.objects.select_for_update().get_or_create(name=name)
        counter.last_value += 1
        counter.save(update_fields=["last_value"])
        return counter.last_value


class Bill(models.Model):
    STATUS_UNPAID = "unpaid"
    STATUS_PAID = "paid"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_UNPAID, _("Unpaid")),
        (STATUS_PAID, _("Paid")),
        (STATUS_CANCELLED, _("Cancelled")),
    ]

    PAYMENT_CASH = "cash"
    PAYMENT_CARD = "card"
    PAYMENT_TRANSFER = "transfer"
    PAYMENT_INSURANCE = "insurance"
    PAYMENT_METHOD_CHOICES = [
        (PAYMENT_CASH, _("Cash")),
        (PAYMENT_CARD, _("Card")),
        (PAYMENT_TRANSFER, _("Bank transfer")),
        (PAYMENT_INSURANCE, _("Insurance")),
    ]

    CURRENCY_CHOICES = [
        ("RON", "RON"),
        ("EUR", "EUR"),
    ]

    patient = models.ForeignKey(
        Patient, on_delete=PROTECT_FINALIZED_BILLS, related_name="bills"
    )
    visit = models.ForeignKey(
        Visit,
        on_delete=PROTECT_FINALIZED_BILLS,
        null=True,
        blank=True,
        related_name="bills",
    )
    admission = models.ForeignKey(
        Admission,
        on_delete=PROTECT_FINALIZED_BILLS,
        null=True,
        blank=True,
        related_name="bills",
    )
    consultation_code = models.ForeignKey(
        ConsultationCode, on_delete=models.PROTECT, related_name="bills"
    )
    additional_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="RON")
    created_at = models.DateTimeField(default=timezone.now)
    invoice_number = models.PositiveIntegerField(unique=True, editable=False)
    status = models.CharField(
        max_length=10, choices=STATUS_CHOICES, default=STATUS_UNPAID
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_method = models.CharField(
        max_length=20, choices=PAYMENT_METHOD_CHOICES, blank=True
    )

    created_by = created_by_field()

    history = HistoricalRecords()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    (models.Q(visit__isnull=False) & models.Q(admission__isnull=True))
                    | (models.Q(visit__isnull=True) & models.Q(admission__isnull=False))
                ),
                name="bill_requires_single_encounter",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="unpaid")
                    | (
                        models.Q(paid_at__isnull=False)
                        & ~models.Q(payment_method="")
                    )
                    | models.Q(status="cancelled")
                ),
                name="bill_paid_requires_payment_details",
            ),
        ]
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"Bill {self.pk} for {self.patient.firstname} {self.patient.lastname}"

    @property
    def invoice_label(self):
        return f"INV-{self.invoice_number:06d}" if self.invoice_number else ""

    @property
    def is_editable(self):
        return self.status == self.STATUS_UNPAID

    # Fields that may still change once a bill is no longer unpaid.
    _LOCKED_ALLOWED_CHANGES = {"status"}

    def _check_locked_changes(self):
        """Paid bills can only be cancelled; cancelled bills are final."""
        original = Bill.objects.filter(pk=self.pk).first()
        if original is None or original.status == self.STATUS_UNPAID:
            return
        if original.status == self.STATUS_CANCELLED:
            changed = self._changed_fields(original)
            if changed:
                raise ValidationError(_("Cancelled bills cannot be changed."))
            return
        # original is paid
        changed = self._changed_fields(original)
        if changed - self._LOCKED_ALLOWED_CHANGES or (
            "status" in changed and self.status != self.STATUS_CANCELLED
        ):
            raise ValidationError(_("Paid bills cannot be edited, only cancelled."))

    def _changed_fields(self, original):
        return {
            f.attname
            for f in self._meta.concrete_fields
            if not f.primary_key
            and f.to_python(getattr(self, f.attname))
            != getattr(original, f.attname)
        }

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pk:
                self._check_locked_changes()
            if not self.invoice_number:
                self.invoice_number = InvoiceCounter.next_value()
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if Bill.objects.filter(pk=self.pk).exclude(status=self.STATUS_UNPAID).exists():
            raise models.ProtectedError(
                _("Paid or cancelled bills cannot be deleted."), [self]
            )
        return super().delete(*args, **kwargs)

    def mark_paid(self, payment_method, paid_at=None):
        if self.status != self.STATUS_UNPAID:
            raise ValidationError(_("Only unpaid bills can be marked as paid."))
        valid_methods = {m for m, _label in self.PAYMENT_METHOD_CHOICES}
        if payment_method not in valid_methods:
            raise ValidationError(_("Select a valid payment method."))
        self.status = self.STATUS_PAID
        self.payment_method = payment_method
        self.paid_at = paid_at or timezone.now()
        self.save()

    def cancel(self):
        if self.status == self.STATUS_CANCELLED:
            raise ValidationError(_("This bill is already cancelled."))
        self.status = self.STATUS_CANCELLED
        self.save()

    @property
    def total_cost(self):
        fixed_cost = (
            Decimal(str(self.consultation_code.fixed_cost))
            if self.consultation_code
            else Decimal("0.00")
        )
        additional_cost = Decimal(str(self.additional_cost))
        return fixed_cost + additional_cost

    def clean(self):
        super().clean()
        if self.pk:
            self._check_locked_changes()
        if self.status == self.STATUS_PAID and not (
            self.paid_at and self.payment_method
        ):
            raise ValidationError(
                _("Paid bills require a payment date and payment method.")
            )

        if bool(self.visit_id) == bool(self.admission_id):
            raise ValidationError(
                _("Select either a visit or an admission for the bill.")
            )

        if (
            self.visit_id
            and self.patient_id
            and self.visit.patientnumber_id != self.patient_id
        ):
            raise ValidationError(
                _("The selected visit must belong to the selected patient.")
            )

        if (
            self.admission_id
            and self.patient_id
            and self.admission.patient_id != self.patient_id
        ):
            raise ValidationError(
                _("The selected admission must belong to the selected patient.")
            )


class MedicationPlan(models.Model):
    patient = models.OneToOneField(
        Patient, on_delete=models.CASCADE, related_name="medication_plan"
    )
    created_at = models.DateTimeField(default=timezone.now)
    history = HistoricalRecords()

    def __str__(self):
        return f"Medication Plan for {self.patient}"


class MedicationEntry(models.Model):
    plan = models.ForeignKey(
        MedicationPlan, on_delete=models.CASCADE, related_name="entries"
    )
    name = EncryptedTextField(max_length=255)
    quantity = EncryptedTextField(max_length=255)
    frequency = EncryptedTextField(max_length=255)
    extra_indications = EncryptedTextField(max_length=1000, null=True, blank=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.name} ({self.plan.patient})"


class ClinicalMeasurement(models.Model):
    patient = models.ForeignKey(
        Patient, on_delete=models.CASCADE, related_name="measurements"
    )
    measured_at = models.DateField(verbose_name=_("Measurement Date"))
    sequence = models.PositiveIntegerField(verbose_name=_("Sequence"))

    systolic_bp = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("Systolic Blood Pressure")
    )
    diastolic_bp = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("Diastolic Blood Pressure")
    )
    heart_rate = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("Heart Rate")
    )
    respiratory_rate = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("Respiratory Rate")
    )
    spo2 = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        verbose_name=_("Oxygen Saturation (SpO₂)"),
    )
    body_temperature = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        verbose_name=_("Body Temperature"),
    )

    weight_kg = models.DecimalField(
        max_digits=5, decimal_places=1, null=True, blank=True, verbose_name=_("Weight")
    )
    height_cm = models.DecimalField(
        max_digits=5, decimal_places=1, null=True, blank=True, verbose_name=_("Height")
    )

    total_cholesterol = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Total Cholesterol"),
    )
    ldl_cholesterol = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("LDL Cholesterol"),
    )
    hdl_cholesterol = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("HDL Cholesterol"),
    )
    triglycerides = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Triglycerides"),
    )

    blood_glucose = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("Blood Glucose"),
    )

    lvef = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        verbose_name=_("Left Ventricular Ejection Fraction (LVEF)"),
    )
    nt_probnp = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name=_("NT-proBNP"),
    )

    qtc_interval = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("QTc Interval")
    )
    pr_interval = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("PR Interval")
    )
    qrs_duration = models.PositiveSmallIntegerField(
        null=True, blank=True, verbose_name=_("QRS Duration")
    )

    notes = EncryptedTextField(null=True, blank=True, verbose_name=_("Notes"))
    created_by = created_by_field()

    history = HistoricalRecords()

    class Meta:
        ordering = ["-measured_at", "-sequence"]
        unique_together = [("patient", "sequence")]
        verbose_name = _("Clinical Measurement")
        verbose_name_plural = _("Clinical Measurements")

    @classmethod
    def next_sequence_for(cls, patient_id):
        # Max + 1, not count + 1: deletions leave gaps, so count can reuse
        # an existing sequence (#49).
        current = cls.objects.filter(patient_id=patient_id).aggregate(
            max_seq=Max("sequence")
        )["max_seq"]
        return (current or 0) + 1

    def save(self, *args, **kwargs):
        # One transaction around both the sequence lookup and the insert, so
        # the patient-row lock below is held until the new row is written.
        with transaction.atomic():
            if not self.pk and not self.sequence:
                # Lock the patient row so concurrent saves for the same
                # patient serialise (no-op on SQLite, which locks the DB).
                Patient.objects.select_for_update().filter(
                    pk=self.patient_id
                ).first()
                self.sequence = self.next_sequence_for(self.patient_id)
            super().save(*args, **kwargs)

    @property
    def computed_bmi(self):
        if self.weight_kg and self.height_cm and self.height_cm > 0:
            return round(float(self.weight_kg) / (float(self.height_cm) / 100) ** 2, 1)
        return None

    def __str__(self):
        return f"Measurement #{self.sequence} – {self.patient} ({self.measured_at})"


class AuditLog(models.Model):
    """
    Immutable audit trail for HIPAA compliance.
    Tracks all Patient and Visit access with user, timestamp, and action.
    """

    ACTION_CHOICES = [
        ("GET", _("Read")),
        ("POST", _("Create")),
        ("PUT", _("Update")),
        ("DELETE", _("Delete")),
        ("PATCH", _("Partial Update")),
    ]

    user = models.ForeignKey(get_user_model(), on_delete=models.PROTECT)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    path = models.CharField(max_length=255)
    status_code = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["-timestamp"]),
            models.Index(fields=["user", "-timestamp"]),
        ]

    def __str__(self):
        return f"{self.user} - {self.action} - {self.path} - {self.timestamp}"
