from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.utils.functional import cached_property
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from ..forms import MedicalLetterForm
from ..models import Allergy, ClinicProfile, Visit


@method_decorator(never_cache, name="dispatch")
class MedicalLetterView(LoginRequiredMixin, TemplateView):
    """Render a new print preview, not an issued or archived document."""

    template_name = "registryform/medical_letter_setup.html"

    @cached_property
    def visit(self):
        return get_object_or_404(Visit.objects.select_related("patient", "note"), pk=self.kwargs["pk"])

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            visit=self.visit,
            note=getattr(self.visit, "note", None),
            patient_allergies=Allergy.for_patient(self.visit.patient),
            **ClinicProfile.header_context(),
            **kwargs,
        )

    def get(self, request, *args, **kwargs):
        return self.render_to_response(self.get_context_data(form=MedicalLetterForm()))

    def post(self, request, *args, **kwargs):
        form = MedicalLetterForm(request.POST)
        context = self.get_context_data(form=form)
        if not context["clinic"] or not context["note"]:
            return self.render_to_response(context, status=409)
        if not form.is_valid():
            return self.render_to_response(context, status=400)

        # The registry audit middleware records this successful POST separately
        # from GETs and validation failures, without logging the document or form.
        return self.response_class(
            request=request,
            template="registryform/medical_letter_print.html",
            context={
                "clinic": context["clinic"],
                "note": context["note"],
                "visit": self.visit,
                "patient": self.visit.patient,
                "patient_allergies": context["patient_allergies"],
                "issuer": form.cleaned_data["issuer"],
                "diagnoses": self.visit.diagnoses.filter(patient_id=self.visit.patient_id).select_related("code"),
            },
        )
