from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import DecimalField, ExpressionWrapper, F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

from .common import created_by_field
from .patients import Patient
from .scheduling import Admission, Visit

PROTECTED_DELETE_MESSAGE = _(
    "Cannot delete this record because it has paid or cancelled bills. "
    "Bills with an invoice number must be kept."
)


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
            PROTECTED_DELETE_MESSAGE,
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
    class Status(models.TextChoices):
        UNPAID = "unpaid", _("Unpaid")
        PAID = "paid", _("Paid")
        CANCELLED = "cancelled", _("Cancelled")

    class PaymentMethod(models.TextChoices):
        CASH = "cash", _("Cash")
        CARD = "card", _("Card")
        TRANSFER = "transfer", _("Bank transfer")
        INSURANCE = "insurance", _("Insurance")

    STATUS_UNPAID = Status.UNPAID
    STATUS_PAID = Status.PAID
    STATUS_CANCELLED = Status.CANCELLED
    STATUS_CHOICES = Status.choices
    PAYMENT_CASH = PaymentMethod.CASH
    PAYMENT_CARD = PaymentMethod.CARD
    PAYMENT_TRANSFER = PaymentMethod.TRANSFER
    PAYMENT_INSURANCE = PaymentMethod.INSURANCE
    PAYMENT_METHOD_CHOICES = PaymentMethod.choices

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
    additional_cost = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)]
    )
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
        return f"Bill {self.pk} for {self.patient.full_name}"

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

    @staticmethod
    def total_cost_expression():
        return ExpressionWrapper(
            F("consultation_code__fixed_cost") + F("additional_cost"),
            output_field=DecimalField(max_digits=12, decimal_places=2),
        )

    def validate_constraints(self, exclude=None):
        # clean() already explains a missing or double encounter in plain
        # words, so skip Django's generic "Constraint … is violated" message
        # for bill_requires_single_encounter. The database still enforces it.
        exclude = set(exclude or ()) | {"visit", "admission"}
        super().validate_constraints(exclude=exclude)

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
            and self.visit.patient_id != self.patient_id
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
