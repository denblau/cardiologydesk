from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from .common import created_by_field
from .patients import Patient
from .scheduling import Admission, Visit


class DiagnosisCode(models.Model):
    """An ICD-10 code (#61). Seeded with common cardiology codes; more can be
    added in the admin. Codes and names are reference data, not PHI."""

    code = models.CharField(max_length=10, unique=True, verbose_name=_("Code"))
    name_en = models.CharField(max_length=255, verbose_name=_("Name (English)"))
    name_ro = models.CharField(max_length=255, blank=True, verbose_name=_("Name (Romanian)"))
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Offered in the picker"),
        help_text=_("Untick to stop offering a code without touching existing diagnoses."),
    )
    history = HistoricalRecords()

    class Meta:
        ordering = ["code"]
        verbose_name = _("Diagnosis code")
        verbose_name_plural = _("Diagnosis codes")

    def __str__(self):
        return f"{self.code} – {self.name}"

    @property
    def name(self):
        """The name in the user's language: Romanian when set, else English."""
        if self.name_ro and (get_language() or "").startswith("ro"):
            return self.name_ro
        return self.name_en


class Diagnosis(models.Model):
    """A diagnosis on a patient's problem list (#61)."""

    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        RESOLVED = "resolved", _("Resolved")

    patient = models.ForeignKey(
        Patient, on_delete=models.CASCADE, related_name="diagnoses"
    )
    code = models.ForeignKey(
        DiagnosisCode, on_delete=models.PROTECT, related_name="diagnoses", verbose_name=_("Code")
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE, verbose_name=_("Status")
    )
    onset_date = models.DateField(null=True, blank=True, verbose_name=_("Onset date"))
    visit = models.ForeignKey(
        Visit, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="diagnoses", verbose_name=_("Visit"),
    )
    admission = models.ForeignKey(
        Admission, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="diagnoses", verbose_name=_("Admission"),
    )
    notes = EncryptedTextField(max_length=2000, null=True, blank=True, verbose_name=_("Notes"))
    recorded_at = models.DateTimeField(default=timezone.now, editable=False)

    created_by = created_by_field()
    history = HistoricalRecords()

    class Meta:
        ordering = ["status", "code__code", "pk"]
        verbose_name = _("Diagnosis")
        verbose_name_plural = _("Diagnoses")

    def __str__(self):
        return str(self.code)

    def clean(self):
        super().clean()
        if self.visit_id and self.admission_id:
            raise ValidationError(
                _("Link the diagnosis to a visit or an admission, not both.")
            )
        if (
            self.status == self.Status.ACTIVE
            and self.patient_id
            and self.code_id
            and Diagnosis.objects.filter(
                patient_id=self.patient_id, code_id=self.code_id, status=self.Status.ACTIVE
            ).exclude(pk=self.pk).exists()
        ):
            raise ValidationError(
                {"code": _("This patient already has this diagnosis as an active problem.")}
            )
        for field in ("visit", "admission"):
            encounter = getattr(self, field)
            if encounter and self.patient_id and encounter.patient_id != self.patient_id:
                raise ValidationError(
                    {field: _("This belongs to another patient.")}
                )
