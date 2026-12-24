from django.db import models, transaction
from django.utils.translation import gettext_lazy as _
from encrypted_model_fields.fields import EncryptedTextField
from simple_history.models import HistoricalRecords

from .recalls import Recall
from .scheduling import Visit

NOTE_SECTION_MAX_LENGTH = 4000


def _note_section(verbose_name):
    return EncryptedTextField(
        max_length=NOTE_SECTION_MAX_LENGTH, null=True, blank=True, verbose_name=verbose_name
    )


class VisitNote(models.Model):
    """Structured consultation notes for one visit (#62).

    The reason for the visit stays on ``Visit.reason`` because it is written
    when booking. A note is created the first time someone saves the notes
    page, so opening the page writes nothing.
    """

    visit = models.OneToOneField(Visit, on_delete=models.CASCADE, related_name="note")
    history_of_present_illness = _note_section(_("History of present illness"))
    physical_examination = _note_section(_("Physical examination"))
    ecg_interpretation = _note_section(_("ECG interpretation"))
    assessment = _note_section(_("Assessment"))
    plan = _note_section(_("Plan and recommendations"))
    follow_up_date = models.DateField(null=True, blank=True, verbose_name=_("Next follow-up"))
    updated_at = models.DateTimeField(auto_now=True, verbose_name=_("Last updated"))

    history = HistoricalRecords()

    class Meta:
        verbose_name = _("Consultation notes")
        verbose_name_plural = _("Consultation notes")

    SECTIONS = (
        "history_of_present_illness",
        "physical_examination",
        "ecg_interpretation",
        "assessment",
        "plan",
    )

    def __str__(self):
        return f"Notes for {self.visit}"

    def save(self, *args, **kwargs):
        with transaction.atomic():
            Visit.objects.select_for_update().only("pk").get(pk=self.visit_id)
            saved_date = type(self).objects.filter(pk=self.pk).values_list("follow_up_date", flat=True)
            before = saved_date.first()
            super().save(*args, **kwargs)
            after = type(self).objects.values_list("follow_up_date", flat=True).get(pk=self.pk)
            if after != before:
                history = self.history.first()
                Recall.sync_for_note(self, after, history.history_user if history else None)

    @property
    def is_empty(self):
        return not self.follow_up_date and not any(getattr(self, f) for f in self.SECTIONS)