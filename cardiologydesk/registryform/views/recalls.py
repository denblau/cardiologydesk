from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import ListView

from ..models import Doctor, Recall
from .mixins import PaginationContextMixin
from .params import _parse_positive_int, _parse_query_date


class RecallQueueView(LoginRequiredMixin, PaginationContextMixin, ListView):
    template_name = "registryform/recall_queue.html"
    context_object_name = "recalls"
    paginate_by = 25

    def get_queryset(self):
        qs = Recall.objects.needing_review()
        doctor = _parse_positive_int(self.request.GET.get("doctor"))
        from_date = _parse_query_date(self.request.GET.get("from"))
        to_date = _parse_query_date(self.request.GET.get("to"))
        if doctor:
            qs = qs.filter(note__visit__doctor_id=doctor)
        if from_date:
            qs = qs.filter(due_on__gte=from_date)
        if to_date:
            qs = qs.filter(due_on__lte=to_date)
        return qs.order_by("due_on", "pk").select_related("note__visit__patient", "note__visit__doctor").only(
            "due_on", "note__visit__start_time", "note__visit__room_id", "note__visit__patient__first_name",
            "note__visit__patient__last_name", "note__visit__doctor__first_name", "note__visit__doctor__last_name",
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            today=timezone.localdate(timezone=timezone.get_default_timezone()),
            doctors=Doctor.objects.order_by("last_name", "first_name", "pk"),
            selected_doctor=_parse_positive_int(self.request.GET.get("doctor")),
            from_date=_parse_query_date(self.request.GET.get("from")),
            to_date=_parse_query_date(self.request.GET.get("to")),
        )
        return context


class RecallResolveView(LoginRequiredMixin, View):
    """Staff record the outcome by hand, e.g. when the booking was never linked."""

    def post(self, request, pk):
        state = request.POST.get("state")
        if state not in (Recall.State.COMPLETED, Recall.State.DECLINED, Recall.State.SUPERSEDED):
            return HttpResponseBadRequest()
        with transaction.atomic():
            get_object_or_404(Recall.objects.select_for_update().only("pk"), pk=pk)
            recall = get_object_or_404(Recall.objects.needing_review(), pk=pk)
            recall.resolve(Recall.State(state), request.user)
        messages.success(request, _("Follow-up updated."))
        return redirect("recall_queue")
