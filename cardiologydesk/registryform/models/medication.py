
from django.db import models
from django.utils import timezone
from encrypted_model_fields.fields import (
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from .patients import Patient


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
