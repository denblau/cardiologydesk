from datetime import UTC

from django import forms
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.signing import Signer
from django.db import transaction
from django.forms.models import model_to_dict
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.formats import date_format
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, DetailView

from ..form_mixins import FormControlMixin
from ..models import ECGReport, Investigation
from .mixins import PatientTabMixin


class ECGForm(FormControlMixin, forms.ModelForm):
    confirm = forms.BooleanField(required=False, label=_("I have reviewed the differences. Keep both readings."))
    action = forms.ChoiceField(choices=[("draft", "draft"), ("release", "release")], widget=forms.HiddenInput)
    previous = forms.IntegerField(widget=forms.HiddenInput)
    exam_token = forms.CharField(widget=forms.HiddenInput)
    field_suffixes = {"heart_rate": "bpm", "axis": "°", "pr_interval": "ms", "qrs_duration": "ms",
                      "qt_interval": "ms", "qtc_interval": "ms"}

    class Meta:
        model = ECGReport
        fields = ("reporting_doctor", "measurement", "rhythm", "heart_rate", "axis", "pr_interval", "qrs_duration",
                  "qt_interval", "qtc_interval", "correction_method", "st_t", "interpretation")
        widgets = {"rhythm": forms.TextInput(), "correction_method": forms.TextInput(),
                   "st_t": forms.Textarea(attrs={"rows": 2}), "interpretation": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, study, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.study = study
        exam = (study.pk, study.performer_id, study.performed_at.astimezone(UTC).isoformat())
        self.initial["exam_token"] = Signer(salt="ecg-exam").signature(str(exam))
        field = self.fields["measurement"]
        field.queryset = study.visit.patient.measurements.all()
        field.label_from_instance = lambda m: f"#{m.sequence} · {date_format(m.measured_at, 'SHORT_DATE_FORMAT')}"
        field.help_text = _("Compare readings only. Neither the measurement nor consultation notes will be changed.")

    def clean(self):
        data = super().clean()
        if data.get("action") == "release" and not data.get("interpretation"):
            self.add_error("interpretation", _("Enter an interpretation before releasing the report."))
        if data.get("measurement"):
            self.check_readings(data)
        return data

    def check_readings(self, data):
        measurement = self.fields["measurement"].queryset.select_for_update().filter(pk=data["measurement"].pk).first()
        if not measurement:
            self.add_error("measurement", _("Measurement no longer available."))
            return
        self.differences = []
        for name in ("heart_rate", "pr_interval", "qrs_duration", "qtc_interval"):
            reading, recorded = data.get(name), getattr(measurement, name)
            if reading is not None and recorded is not None and reading != recorded:
                self.differences.append((self.fields[name].label, reading, recorded, self.field_suffixes[name]))
        if not self.differences:
            return
        # Confirm only the differences that were actually shown, even across concurrent edits.
        key = (self.instance.study_id, measurement.pk, self.differences)
        self.comparison = Signer(salt="ecg-comparison").signature(str(key))
        if not constant_time_compare(self.data.get("comparison", ""), self.comparison):
            self.data = self.data.copy()
            self.data.pop("confirm", None)
            data.pop("confirm", None)
        if not data.get("confirm"):
            self.add_error("confirm", _("Review and confirm the conflicting readings."))


class ECGReportView(LoginRequiredMixin, PatientTabMixin, SuccessMessageMixin, CreateView):
    form_class = ECGForm
    template_name = "registryform/ecg.html"
    patient_tab = "patient_visits"
    success_message = _("ECG draft saved.")

    @cached_property
    def study(self):
        studies = Investigation.objects.filter(
            kind=Investigation.Kind.RESTING_ECG, performed_at__isnull=False,
            status__in=[Investigation.Status.PERFORMED, Investigation.Status.REPORT_AVAILABLE],
        )
        if self.request.method == "POST":
            studies = studies.select_for_update()
        return get_object_or_404(studies, pk=self.kwargs["study_pk"], visit_id=self.kwargs["pk"])

    @property
    def patient(self):
        return self.study.visit.patient

    @cached_property
    def latest(self):
        return self.study.ecg_reports.first()

    def get_form_kwargs(self):
        return dict(super().get_form_kwargs(), study=self.study)

    def get_initial(self):
        if self.latest:
            return dict(model_to_dict(self.latest, fields=ECGForm.Meta.fields), previous=self.latest.pk)
        return {"previous": 0, "reporting_doctor": self.study.reviewer_id}

    def get_context_data(self, **kwargs):
        revisions = self.study.ecg_reports.select_related("created_by")
        return super().get_context_data(study=self.study, revisions=revisions, **kwargs)

    @transaction.atomic
    def post(self, *args, **kwargs):
        return super().post(*args, **kwargs)

    def form_valid(self, form):
        if (
            form.cleaned_data["previous"] != (self.latest.pk if self.latest else 0)
            or not constant_time_compare(form.cleaned_data["exam_token"], form.initial["exam_token"])
        ):
            form.add_error(None, _("This report changed. Reload before saving."))
            return self.form_invalid(form)
        form.instance.performed_at = self.study.performed_at
        form.instance.performer = self.study.performer
        form.instance.created_by = self.request.user
        if form.cleaned_data["action"] == "release":
            form.instance.released_at = timezone.now()
            self.success_message = _("ECG report released.")
        response = super().form_valid(form)
        if self.object.released_at:
            # Keep an external report reference supplied before structured reporting.
            prior = self.study.ecg_reports.filter(released_at__isnull=False).exclude(pk=self.object.pk).first()
            reference = self.study.report_reference
            if not reference or (prior and reference == str(prior)):
                reference = str(self.object)
            self.study.release(reference)
        return response

    def get_success_url(self):
        if self.object.released_at:
            return reverse("ecg_summary", args=[self.study.visit_id, self.study.pk, self.object.pk])
        return reverse("ecg_report", args=[self.study.visit_id, self.study.pk])


class ECGSummaryView(LoginRequiredMixin, PatientTabMixin, DetailView):
    template_name = "registryform/ecg_summary.html"
    patient_tab = "patient_visits"
    context_object_name = "report"
    pk_url_kwarg = "revision"

    def get_queryset(self):
        return ECGReport.objects.filter(study_id=self.kwargs["study_pk"], study__visit_id=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        return super().get_context_data(revisions=self.object.study.ecg_reports.only("pk", "released_at"), **kwargs)

    @property
    def patient(self):
        return self.object.study.visit.patient
