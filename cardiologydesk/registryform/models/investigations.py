import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import EncryptedTextField
from simple_history.models import HistoricalRecords

from .common import created_by_field


class Investigation(models.Model):
    """One requested study. Its patient is always the visit's patient."""

    class Status(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        PERFORMED = "performed", _("Performed")
        REPORT_AVAILABLE = "report_available", _("Report available")
        CANCELLED = "cancelled", _("Cancelled")

    class Kind(models.TextChoices):
        RESTING_ECG = "resting_ecg", _("Resting ECG")
        ECHO = "echo", _("Transthoracic echo")
        HOLTER = "holter", _("Holter ECG")
        ABPM = "abpm", _("Ambulatory blood pressure monitoring")
        EXERCISE_ECG = "exercise_ecg", _("Exercise ECG")

    visit = models.ForeignKey("Visit", on_delete=models.PROTECT, related_name="investigations")
    kind = models.CharField(_("Study type"), max_length=16, choices=Kind.choices)
    ordering_doctor = models.ForeignKey(
        "Doctor", on_delete=models.PROTECT, related_name="ordered_investigations", verbose_name=_("Ordering doctor"),
    )
    reviewer = models.ForeignKey(
        "Doctor", on_delete=models.PROTECT, related_name="review_investigations", verbose_name=_("Responsible reviewer"),
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    created_by = created_by_field()
    submission_id = models.UUIDField(default=uuid.uuid4, editable=False)
    status = models.CharField(_("Status"), max_length=16, choices=Status.choices, default=Status.REQUESTED)
    performed_at = models.DateTimeField(_("Exam time"), null=True, blank=True)
    performer = models.ForeignKey(
        "Doctor", null=True, blank=True, on_delete=models.PROTECT, related_name="performed_investigations",
        verbose_name=_("Performed by"),
    )
    report_reference = EncryptedTextField(_("Report reference"), max_length=255, blank=True, default="")
    cancellation_reason = EncryptedTextField(_("Cancellation reason"), max_length=500, blank=True, default="")
    history = HistoricalRecords()

    class Meta:
        ordering = ["-requested_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["visit", "submission_id"], name="unique_investigation_submission"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} #{self.pk}"

    def _require_status(self, *allowed):
        if self.status not in allowed:
            raise ValidationError(_("This action is not possible in the study's current state."))

    def perform(self, performed_at, performer=None):
        """Record the exam, or correct its details before the report is available."""
        self._require_status(self.Status.REQUESTED, self.Status.PERFORMED)
        self.status, self.performed_at, self.performer = self.Status.PERFORMED, performed_at, performer
        self.save()

    def release(self, report_reference):
        """Mark the report available, or correct its reference."""
        self._require_status(self.Status.PERFORMED, self.Status.REPORT_AVAILABLE)
        self.status, self.report_reference = self.Status.REPORT_AVAILABLE, report_reference
        self.save()

    def cancel(self, cancellation_reason):
        self._require_status(self.Status.REQUESTED, self.Status.PERFORMED)
        self.status, self.cancellation_reason = self.Status.CANCELLED, cancellation_reason
        self.save()

    def hand_over(self, reviewer):
        self._require_status(self.Status.REQUESTED, self.Status.PERFORMED, self.Status.REPORT_AVAILABLE)
        self.reviewer = reviewer
        self.save()
