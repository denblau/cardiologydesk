from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView

from ..forms import DATETIME_LOCAL_FORMAT, VisitNoteForm, VisitVitalsForm
from ..models import ClinicalMeasurement, Visit, VisitNote
from .mixins import PatientTabMixin


class VisitNoteView(LoginRequiredMixin, PatientTabMixin, TemplateView):
    """Consultation notes for one visit (#62), with the visit's vitals.

    Nothing is written until the page is saved: the note and the vitals
    measurement are created then, and later saves update the same rows.
    """

    template_name = "registryform/visit_notes.html"
    patient_tab = "patient_visits"

    @cached_property
    def visit(self):
        return get_object_or_404(
            Visit.objects.select_related("patient", "doctor", "room"), pk=self.kwargs["pk"]
        )

    @cached_property
    def patient(self):
        return self.visit.patient

    def get_note(self):
        try:
            return self.visit.note
        except VisitNote.DoesNotExist:
            return VisitNote(visit=self.visit)

    def get_measurement(self):
        measurement = self.visit.measurements.order_by("pk").first()
        if measurement is None:
            measurement = ClinicalMeasurement(
                patient=self.patient,
                visit=self.visit,
                measured_at=timezone.localdate(self.visit.start_time),
                created_by=self.request.user,
            )
        return measurement

    def get(self, request, *args, **kwargs):
        return self.render_to_response(self.get_context_data(
            note_form=VisitNoteForm(instance=self.get_note()),
            vitals_form=VisitVitalsForm(instance=self.get_measurement()),
        ))

    def post(self, request, *args, **kwargs):
        note_form = VisitNoteForm(request.POST, instance=self.get_note())
        vitals_form = VisitVitalsForm(request.POST, instance=self.get_measurement())
        if note_form.is_valid() and vitals_form.is_valid():
            try:
                with transaction.atomic():
                    note_form.save()
                    # No empty measurement for a visit without vitals.
                    if vitals_form.instance.pk or vitals_form.has_values:
                        vitals_form.save()
            except ValidationError as exc:
                note_form.add_error(None, exc)
            else:
                messages.success(request, _("Consultation notes saved."))
                return redirect("visit_notes", pk=self.visit.pk)
        return self.render_to_response(self.get_context_data(
            note_form=note_form, vitals_form=vitals_form,
        ))

    def follow_up_url(self, note):
        """A new visit with the same patient, doctor and room on the follow-up date."""
        if not note.pk or not note.follow_up_date or self.patient.is_archived:
            return None
        start = timezone.localtime(self.visit.start_time)
        params = {
            "patient": self.patient.pk,
            "start_time": start.replace(
                year=note.follow_up_date.year,
                month=note.follow_up_date.month,
                day=note.follow_up_date.day,
            ).strftime(DATETIME_LOCAL_FORMAT),
        }
        if self.visit.doctor_id:
            params["doctor"] = self.visit.doctor_id
        if self.visit.room_id:
            params["room"] = self.visit.room_id
        return f"{reverse('visit_new')}?{urlencode(params)}"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        note = context["note_form"].instance
        context.update(
            visit=self.visit,
            diagnoses=self.visit.diagnoses.select_related("code"),
            measurement=context["vitals_form"].instance,
            follow_up_url=self.follow_up_url(note),
            notes_url=reverse("visit_notes", args=[self.visit.pk]),
        )
        return context
