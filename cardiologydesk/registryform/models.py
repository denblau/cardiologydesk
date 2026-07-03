from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedDateField,
    EncryptedIntegerField,
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords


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
    patientnumber = models.ForeignKey(Patient, on_delete=models.CASCADE)
    details = EncryptedTextField(max_length=1000, null=True)
    creationdate = models.DateField(auto_now_add=True)
    visitdatetime = models.DateTimeField()
    duration = models.PositiveIntegerField(
        null=True, help_text=_("Duration in minutes")
    )
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True)

    history = HistoricalRecords()

    def __str__(self):
        return f"Visit {self.pk} for Patient {self.patientnumber.firstname} {self.patientnumber.lastname} on {self.visitdatetime}"


class Admission(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    bed = models.ForeignKey(Bed, on_delete=models.SET_NULL, null=True)
    admission_date = models.DateTimeField()
    discharge_date = models.DateTimeField(null=True, blank=True)
    reason = EncryptedTextField(max_length=1000, null=True)
    notes = EncryptedTextField(max_length=2000, null=True, blank=True)

    history = HistoricalRecords()

    def __str__(self):
        return f"Admission {self.pk} - {self.patient.firstname} {self.patient.lastname}"


class ConsultationCode(models.Model):
    code = models.CharField(max_length=50, unique=True)
    description = models.CharField(max_length=255)
    fixed_cost = models.DecimalField(max_digits=10, decimal_places=2)

    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} - {self.description}"


class Bill(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="bills")
    visit = models.ForeignKey(
        Visit, on_delete=models.CASCADE, null=True, blank=True, related_name="bills"
    )
    admission = models.ForeignKey(
        Admission, on_delete=models.CASCADE, null=True, blank=True, related_name="bills"
    )
    consultation_code = models.ForeignKey(
        ConsultationCode, on_delete=models.PROTECT, related_name="bills"
    )
    additional_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    created_at = models.DateTimeField(default=timezone.now)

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
        ]
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"Bill {self.pk} for {self.patient.firstname} {self.patient.lastname}"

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

    notes = models.TextField(null=True, blank=True, verbose_name=_("Notes"))
    history = HistoricalRecords()

    class Meta:
        ordering = ["-measured_at", "-sequence"]
        unique_together = [("patient", "sequence")]
        verbose_name = _("Clinical Measurement")
        verbose_name_plural = _("Clinical Measurements")

    def save(self, *args, **kwargs):
        if not self.pk and not self.sequence:
            count = ClinicalMeasurement.objects.filter(patient=self.patient).count()
            self.sequence = count + 1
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
