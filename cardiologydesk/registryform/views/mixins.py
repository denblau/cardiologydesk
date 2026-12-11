
from django.contrib import messages
from django.db.models import (
    ProtectedError,
    Q,
)
from django.shortcuts import redirect

from ..models import (
    Bill,
    Patient,
)
from ..models.billing import PROTECTED_DELETE_MESSAGE


class InitialFromQueryMixin:
    initial_from_query = {}

    def get_initial(self):
        initial = super().get_initial()
        for field, parser in self.initial_from_query.items():
            value = parser(self.request.GET.get(field))
            if value is not None:
                initial[field] = value
        return initial


class DeleteSuccessMessageMixin:
    delete_success_message = None

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, self.delete_success_message)
        return response


class PatientDatalistMixin:
    """Injects the patient queryset into template context for datalist rendering.

    Uses the form's own patient choices when it has them, so the datalist
    offers exactly the patients the form accepts (e.g. no archived patients
    for a new booking, #52).
    """

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        form = context.get("form")
        if form is not None and "patient" in form.fields:
            context["patients"] = form.fields["patient"].queryset
        else:
            context["patients"] = Patient.objects.active().by_name()
        return context


class CreatedByMixin:
    """Stamp ``created_by`` with the signed-in user on create (#69)."""

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)


class SearchableListMixin:
    search_fields = []

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get("q", "").strip()
        if q and self.search_fields:
            query = Q()
            for field in self.search_fields:
                query |= Q(**{f"{field}__icontains": q})
            qs = qs.filter(query)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        query_params = self.request.GET.copy()
        query_params.pop("page", None)
        context["pagination_query"] = query_params.urlencode()
        context["pagination_page_range"] = context["paginator"].get_elided_page_range(
            context["page_obj"].number
        )
        return context


class ProtectedDeleteMixin(DeleteSuccessMessageMixin):
    """Refuse deletes that would remove paid or cancelled bills (#68).

    Subclasses set ``delete_success_message``. The confirm page lists the
    blocking bills; ``ProtectedError`` from the model is the backstop.
    """

    delete_success_message = None

    def get_finalized_bills(self):
        return self.object.bills.exclude(status=Bill.STATUS_UNPAID)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["finalized_bills"] = self.get_finalized_bills()
        return context

    def form_valid(self, form):
        if self.get_finalized_bills().exists():
            messages.error(self.request, PROTECTED_DELETE_MESSAGE)
            return redirect(self.request.path)
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, PROTECTED_DELETE_MESSAGE)
            return redirect(self.request.path)
        return response
