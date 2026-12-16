from django.conf import settings
from django.core.exceptions import ValidationError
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


class PatientQuerySet(models.QuerySet):
    def active(self):
        """Patients who are not archived (#52)."""
        return self.filter(is_archived=False)

    def by_name(self):
        return self.order_by("last_name", "first_name", "pk")

    def bookable(self, booking=None):
        """Patients a visit or admission can be booked for, by name.

        Active patients, plus the patient an existing booking already has, so
        an archived patient's past bookings can still be edited.
        """
        allowed = models.Q(is_archived=False)
        if booking is not None and booking.pk and booking.patient_id:
            allowed |= models.Q(pk=booking.patient_id)
        return self.filter(allowed).by_name()


class Patient(models.Model):
    """A patient's record. Never deleted from the app, only archived (#52)."""

    class Sex(models.TextChoices):
        MALE = "male", _("Male")
        FEMALE = "female", _("Female")

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    medical_history = EncryptedTextField(max_length=1000, null=True, blank=True)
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
    # Archiving replaces deleting (#52): medical and billing records must be
    # kept, so an archived patient keeps everything but can't be booked.
    is_archived = models.BooleanField(_("Archived"), default=False, db_index=True)
    archived_at = models.DateTimeField(_("Archived at"), null=True, blank=True, editable=False)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
        verbose_name=_("Archived by"),
    )

    objects = PatientQuerySet.as_manager()
    history = HistoricalRecords()

    def __str__(self):
        return f"Patient {self.pk} - {self.full_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def upcoming_bookings(self):
        """Visits still to come and admissions not yet over, which block archiving."""
        now = timezone.now()
        visits = self.visit_set.filter(start_time__gte=now).exclude(
            status__in=self.visit_set.model.INACTIVE_STATUSES
        )
        admissions = self.admission_set.filter(discharge_date__gt=now)
        return visits.order_by("start_time"), admissions.order_by("admission_date")

    def unpaid_bill_totals(self):
        """Unpaid balance per currency: [{"currency", "total", "count"}, ...]."""
        bills = self.bills.filter(status=self.bills.model.STATUS_UNPAID)
        return list(
            bills.values("currency")
            .annotate(
                total=models.Sum(self.bills.model.total_cost_expression()),
                count=models.Count("pk"),
            )
            .order_by("currency")
        )

    def archive(self, user):
        """Archive instead of deleting (#52). Refused while bookings are pending."""
        visits, admissions = self.upcoming_bookings()
        if visits.exists() or admissions.exists():
            raise ValidationError(
                _("Cancel or move this patient's upcoming visits and admissions before archiving.")
            )
        self.is_archived = True
        self.archived_at = timezone.now()
        self.archived_by = user
        self.save(update_fields=["is_archived", "archived_at", "archived_by"])

    def restore(self):
        self.is_archived = False
        self.archived_at = None
        self.archived_by = None
        self.save(update_fields=["is_archived", "archived_at", "archived_by"])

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
