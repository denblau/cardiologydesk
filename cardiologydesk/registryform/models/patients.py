from django.core.validators import EmailValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import (
    EncryptedDateField,
    EncryptedTextField,
)
from simple_history.models import HistoricalRecords

from ..validators import validate_cnp


class Patient(models.Model):
    class Sex(models.TextChoices):
        MALE = "male", _("Male")
        FEMALE = "female", _("Female")

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    medical_history = EncryptedTextField(max_length=1000, null=True)
    date_of_birth = EncryptedDateField(null=True)
    cnp = EncryptedTextField(_("CNP"), max_length=13, null=True, blank=True, validators=[validate_cnp])
    sex = models.CharField(_("Sex"), max_length=6, choices=Sex.choices, blank=True)
    phone = EncryptedTextField(_("Phone"), max_length=50, null=True, blank=True)
    email = EncryptedTextField(_("Email"), max_length=254, null=True, blank=True, validators=[EmailValidator()])
    address = EncryptedTextField(_("Address"), max_length=500, null=True, blank=True)
    emergency_contact_name = EncryptedTextField(_("Emergency contact name"), max_length=200, null=True, blank=True)
    emergency_contact_phone = EncryptedTextField(_("Emergency contact phone"), max_length=50, null=True, blank=True)
    cnas_insured = models.BooleanField(_("CNAS insured"), null=True, blank=True)
    insurance_house = EncryptedTextField(_("Insurance house"), max_length=200, null=True, blank=True)
    private_insurer = EncryptedTextField(_("Private insurer"), max_length=200, null=True, blank=True)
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
