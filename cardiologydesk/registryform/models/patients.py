from django.db import models
from django.utils import timezone
from encrypted_model_fields.fields import (
    EncryptedDateField,
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords


class Patient(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    medical_history = EncryptedTextField(max_length=1000, null=True)
    date_of_birth = EncryptedDateField(null=True)
    registration_date = models.DateTimeField(default=timezone.now)

    history = HistoricalRecords()

    def __str__(self):
        return f"Patient {self.pk} - {self.full_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def computed_age(self):
        """Compute age in years from `date_of_birth` on demand.

        Returns int or None if `date_of_birth` is not set.
        """
        dob = self.date_of_birth
        if not dob:
            return None
        today = timezone.localdate()
        if hasattr(dob, "date"):
            dob = dob.date()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
