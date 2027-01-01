
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Max
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from .common import created_by_field
from .patients import Patient
from .scheduling import Visit


class ClinicalMeasurement(models.Model):
    patient = models.ForeignKey(
        Patient, on_delete=models.CASCADE, related_name="measurements"
    )
    # Set when the vitals were entered on a visit's notes page (#62).
    visit = models.ForeignKey(
        Visit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="measurements",
        verbose_name=_("Visit"),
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

    def clean(self):
        super().clean()
        if self.pk and self.ecg_reports.exclude(study__visit__patient_id=self.patient_id).exists():
            raise ValidationError(_("A measurement linked to an ECG must stay with its patient."))

    def save(self, *args, **kwargs):
        # One transaction around both the sequence lookup and the insert, so
        # the patient-row lock below is held until the new row is written.
        with transaction.atomic():
            if self.pk:
                original = type(self).objects.select_for_update().filter(pk=self.pk).values_list("patient_id", flat=True).first()
                if original != self.patient_id:
                    self.clean()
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
