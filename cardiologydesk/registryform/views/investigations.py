from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView

from ..forms import (
    InvestigationCancelForm,
    InvestigationHandoverForm,
    InvestigationPerformForm,
    InvestigationReleaseForm,
    InvestigationRequestForm,
)
from ..models import Doctor, Investigation, Visit
from .mixins import PatientTabMixin

# action -> (form, Investigation method taking the form's cleaned data)
STUDY_ACTIONS = {
    "perform": (InvestigationPerformForm, "perform"),
    "release": (InvestigationReleaseForm, "release"),
    "cancel": (InvestigationCancelForm, "cancel"),
    "handover": (InvestigationHandoverForm, "hand_over"),
}


class InvestigationListView(LoginRequiredMixin, PatientTabMixin, SuccessMessageMixin, CreateView):
    form_class = InvestigationRequestForm
    template_name = "registryform/investigations.html"
    patient_tab = "patient_visits"
    success_message = _("Investigation requested.")

    @cached_property
    def visit(self):
        return get_object_or_404(Visit.objects.select_related("patient", "doctor"), pk=self.kwargs["pk"])

    @property
    def patient(self):
        return self.visit.patient

    def get_initial(self):
        return {"submission_id": Investigation._meta.get_field("submission_id").get_default(),
                "ordering_doctor": self.visit.doctor_id, "reviewer": self.visit.doctor_id}

    def get_context_data(self, **kwargs):
        investigations = self.visit.investigations.select_related("ordering_doctor", "reviewer", "performer").annotate(
            latest_ecg=Max("ecg_reports__pk"),
            released_ecg=Max("ecg_reports__pk", filter=Q(ecg_reports__released_at__isnull=False)),
        ).order_by("-requested_at", "-pk")
        # A visit has a handful of studies, so one history query each is fine.
        for study in investigations:
            study.entries = study.history.select_related("history_user", "reviewer", "performer").order_by("-history_date", "-history_id")
        return super().get_context_data(
            visit=self.visit,
            can_request=self.can_request,
            doctors=Doctor.objects.order_by("last_name", "first_name", "pk"),
            investigations=investigations,
            **kwargs,
        )

    @property
    def can_request(self):
        return not self.patient.is_archived and self.visit.status not in Visit.INACTIVE_STATUSES

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            get_object_or_404(Visit.objects.select_for_update().only("pk"), pk=self.kwargs["pk"])
            if not self.can_request:
                self.object = None
                return self.render_to_response(self.get_context_data(), status=409)
            return super().post(request, *args, **kwargs)

    def get_success_url(self):
        return reverse("visit_investigations", args=[self.visit.pk])

    def form_valid(self, form):
        submission_id = form.cleaned_data["submission_id"]
        existing = self.visit.investigations.filter(submission_id=submission_id).first()
        if existing:
            return self.handle_resubmission(form, existing)
        form.instance.visit = self.visit
        form.instance.created_by = self.request.user
        form.instance.submission_id = submission_id
        return super().form_valid(form)

    def handle_resubmission(self, form, existing):
        """Ignore a true replay. Report a reused form with other choices (e.g. after Back)."""
        original = existing.history.earliest()  # the reviewer may have been handed over since
        data = form.cleaned_data
        if (data["kind"], data["ordering_doctor"].pk, data["reviewer"].pk) == (
            original.kind, original.ordering_doctor_id, original.reviewer_id,
        ):
            return redirect(self.get_success_url())
        form.data = form.data.copy()
        form.data["submission_id"] = str(Investigation._meta.get_field("submission_id").get_default())
        form.add_error(None, _("This form was already used, so nothing new was requested. Submit again to add it."))
        self.object = None
        return self.render_to_response(self.get_context_data(form=form), status=409)


class InvestigationUpdateView(InvestigationListView):
    """POST-only: one action on one study of this visit."""

    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            study = get_object_or_404(
                Investigation.objects.select_for_update(), pk=self.kwargs["study_pk"], visit_id=self.kwargs["pk"],
            )
            action = request.POST.get("action")
            if action == "release" and study.ecg_reports.filter(released_at__isnull=False).exists():
                return self.refuse(study, [_("Use the ECG report to release a correction.")], 409)
            if action not in STUDY_ACTIONS:
                return self.refuse(study, [_("Unknown action.")], 400)
            form_class, method = STUDY_ACTIONS[action]
            form = form_class(request.POST)
            if not form.is_valid():
                return self.refuse(study, [error for errors in form.errors.values() for error in errors], 400)
            try:
                getattr(study, method)(**form.cleaned_data)
            except ValidationError as exc:
                return self.refuse(study, exc.messages, 409)
        messages.success(request, _("Investigation updated."))
        return redirect(self.get_success_url())

    def refuse(self, study, errors, status):
        self.object = None
        context = self.get_context_data(
            form=InvestigationRequestForm(initial=self.get_initial()),
            update_error=f"{study}: {' '.join(str(error) for error in errors)}",
        )
        return self.render_to_response(context, status=status)
