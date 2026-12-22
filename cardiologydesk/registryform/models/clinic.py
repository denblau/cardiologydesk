from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords


class ClinicProfile(models.Model):
    display_name = models.CharField(_("Display name"), max_length=200)
    legal_name = models.CharField(_("Legal name"), max_length=255, blank=True)
    tax_id = models.CharField("CUI/CIF", max_length=50, blank=True)
    registered_address = models.TextField(_("Registered address"), blank=True)
    practice_address = models.TextField(_("Practice address"), blank=True)
    phone = models.CharField(_("Phone"), max_length=50, blank=True)
    email = models.EmailField(_("Email"), blank=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = _("Clinic profile")
        verbose_name_plural = _("Clinic profile")
        constraints = [models.UniqueConstraint(models.Value(1), name="single_clinic_profile")]

    def __str__(self):
        return self.display_name

    @classmethod
    def header_context(cls):
        """Snapshot for new documents only. Archive the rendered document at issuance."""
        return {"clinic": cls.objects.values().first()}
