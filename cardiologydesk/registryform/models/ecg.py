from django.db import models
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import EncryptedTextField
from simple_history.models import HistoricalRecords

from .common import created_by_field


class ECGReport(models.Model):
    """One saved revision of a resting ECG. A later draft never replaces a release."""

    study = models.ForeignKey("Investigation", on_delete=models.PROTECT, related_name="ecg_reports")
    performed_at = models.DateTimeField(editable=False)
    performer = models.ForeignKey("Doctor", null=True, editable=False, related_name="+", on_delete=models.PROTECT)
    reporting_doctor = models.ForeignKey("Doctor", on_delete=models.PROTECT, verbose_name=_("Reporting doctor"))
    measurement = models.ForeignKey(
        "ClinicalMeasurement", null=True, blank=True, on_delete=models.PROTECT,
        verbose_name=_("Linked measurement"), related_name="ecg_reports",
    )
    rhythm = EncryptedTextField(_("Rhythm"), blank=True)
    heart_rate = models.PositiveSmallIntegerField(_("Heart rate"), blank=True, null=True)
    axis = models.SmallIntegerField(_("Axis"), blank=True, null=True)
    pr_interval = models.PositiveSmallIntegerField("PR", blank=True, null=True)
    qrs_duration = models.PositiveSmallIntegerField("QRS", blank=True, null=True)
    qt_interval = models.PositiveSmallIntegerField("QT", blank=True, null=True)
    qtc_interval = models.PositiveSmallIntegerField("QTc", blank=True, null=True)
    correction_method = EncryptedTextField(_("QT correction method"), blank=True)
    st_t = EncryptedTextField(_("ST–T findings"), blank=True)
    interpretation = EncryptedTextField(_("Interpretation"), blank=True)
    created_by = created_by_field()
    created_at = models.DateTimeField(auto_now_add=True)
    released_at = models.DateTimeField(null=True, editable=False)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-pk"]

    def __str__(self):
        return f"ECG #{self.pk}"
