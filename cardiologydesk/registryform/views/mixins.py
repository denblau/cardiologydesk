
from django.contrib import messages
from django.db.models import (
    ProtectedError,
    Q,
)
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _

from ..models import (
    Bill,
    Patient,
)


class PatientDatalistMixin:
    """Injects the patient queryset into template context for datalist rendering."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["patients"] = Patient.objects.order_by("last_name", "first_name", "pk")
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


PROTECTED_DELETE_MESSAGE = _(
    "Cannot delete this record because it has paid or cancelled bills. "
    "Bills with an invoice number must be kept."
)


class ProtectedDeleteMixin:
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
        messages.success(self.request, self.delete_success_message)
        return response
