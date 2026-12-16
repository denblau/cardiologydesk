from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from .common import created_by_field
from .patients import Patient

# Shorter names (e.g. "Fe") would match too many medication names.
MIN_ALLERGY_MATCH_LENGTH = 3


class Allergy(models.Model):
    """An allergy or intolerance (#60), shown as a warning on the patient's pages."""

    class Severity(models.TextChoices):
        SEVERE = "severe", _("Severe")
        MODERATE = "moderate", _("Moderate")
        MILD = "mild", _("Mild")

    patient = models.ForeignKey(
        Patient, on_delete=models.CASCADE, related_name="allergies"
    )
    substance = EncryptedTextField(max_length=255, verbose_name=_("Substance"))
    reaction = EncryptedTextField(
        max_length=500, null=True, blank=True, verbose_name=_("Reaction")
    )
    severity = models.CharField(
        max_length=10,
        choices=Severity.choices,
        default=Severity.MODERATE,
        verbose_name=_("Severity"),
    )
    recorded_on = models.DateField(default=timezone.localdate, verbose_name=_("Recorded on"))

    created_by = created_by_field()
    history = HistoricalRecords()

    class Meta:
        verbose_name = _("Allergy")
        verbose_name_plural = _("Allergies")

    def __str__(self):
        return f"{self.substance} ({self.get_severity_display()})"

    @property
    def label(self):
        """'Penicillin (Severe)', for banners and warnings."""
        return str(self)

    def matches(self, medication_name):
        """True if a medication name and this substance contain one another.

        A simple text match (#60 v1): it catches "Penicillin V" for a
        penicillin allergy, not drug classes (amoxicillin).
        """
        substance = (self.substance or "").strip().casefold()
        name = (medication_name or "").strip().casefold()
        if min(len(substance), len(name)) < MIN_ALLERGY_MATCH_LENGTH:
            return False
        return substance in name or name in substance

    @classmethod
    def ordered(cls, allergies):
        """Most severe first, then by substance (encrypted, so sorted in Python)."""
        rank = {value: i for i, value in enumerate(cls.Severity.values)}
        return sorted(allergies, key=lambda a: (rank.get(a.severity, len(rank)), a.substance.casefold()))

    @classmethod
    def for_patient(cls, patient):
        return cls.ordered(cls.objects.filter(patient=patient))

    @staticmethod
    def flag_medication(entries, allergies):
        """Set `allergy_matches` on each medication entry; returns them as a list."""
        entries = list(entries)
        for entry in entries:
            entry.allergy_matches = [a for a in allergies if a.matches(entry.name)]
        return entries

    @classmethod
    def summaries_by_patient(cls, patient_ids):
        """{patient_id: "Penicillin (Severe), Latex (Mild)"} in one query."""
        grouped = {}
        for allergy in cls.ordered(cls.objects.filter(patient_id__in=patient_ids)):
            grouped.setdefault(allergy.patient_id, []).append(allergy.label)
        return {pk: ", ".join(labels) for pk, labels in grouped.items()}
