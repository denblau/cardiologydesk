from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet
from django.template.loader import render_to_string
from django.utils.translation import gettext_lazy as _
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    Admission,
    Allergy,
    AuditLog,
    Bed,
    Bill,
    ClinicalMeasurement,
    ClinicProfile,
    ConsultationCode,
    Diagnosis,
    DiagnosisCode,
    Doctor,
    ECGReport,
    Encounter,
    Investigation,
    InvoiceCounter,
    Leave,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Recall,
    Room,
    Visit,
    VisitNote,
    WorkingHours,
)


class CreatedByAdminMixin:
    """Show ``created_by`` read-only and stamp it on admin creates (#69)."""

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if "created_by" not in fields:
            fields.append("created_by")
        return fields

    def save_model(self, request, obj, form, change):
        if not change and obj.created_by_id is None:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Patient)
class PatientAdmin(SimpleHistoryAdmin):
    list_display = ["id", "first_name", "last_name", "date_of_birth", "computed_age", "is_archived"]
    list_filter = ["is_archived"]
    search_fields = ["id"]
    # Archive state is changed with the app's Archive/Restore buttons, which
    # record who did it. Hard delete stays here, admin-only (#52).
    readonly_fields = ["is_archived", "archived_at", "archived_by"]
    history_list_display = ["registration_date"]


@admin.register(Visit)
class VisitAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = [
        "id",
        "patient",
        "start_time",
        "duration",
        "created_at",
        "doctor",
        "status",
    ]
    search_fields = ["patient__id"]
    list_filter = ["status"]
    history_list_display = ["status", "start_time", "duration", "created_at"]

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return [*fields, "recall", "status"] if obj and obj.recall_id else fields


@admin.register(VisitNote)
class VisitNoteAdmin(SimpleHistoryAdmin):
    list_display = ["id", "visit", "follow_up_date", "updated_at"]
    raw_id_fields = ["visit"]
    search_fields = ["visit__id"]
    history_list_display = ["follow_up_date", "updated_at"]

    def get_readonly_fields(self, request, obj=None):
        return ("visit",) if obj else ()


@admin.register(Recall)
class RecallAdmin(SimpleHistoryAdmin):
    list_display = ["id", "due_on", "state", "resolved_at", "resolved_by"]
    history_list_display = ["state", "resolved_at", "resolved_by"]
    list_filter = ["state"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class WorkingHoursFormSet(BaseInlineFormSet):
    """Blocks on the same day must not overlap, including rows added together."""

    def clean(self):
        super().clean()
        blocks = []
        for form in self.forms:
            data = getattr(form, "cleaned_data", None) or {}
            if data.get("DELETE") or not all(data.get(k) is not None for k in ("weekday", "start", "end")):
                continue
            blocks.append((data["weekday"], data["start"], data["end"]))
        for i, (day, start, end) in enumerate(blocks):
            for other_day, other_start, other_end in blocks[i + 1:]:
                if day == other_day and start < other_end and other_start < end:
                    raise ValidationError(_("This overlaps another block of hours on the same day."))


class WorkingHoursInline(admin.TabularInline):
    model = WorkingHours
    formset = WorkingHoursFormSet
    extra = 0


class LeaveInline(admin.TabularInline):
    model = Leave
    extra = 0


# Doctor model is only managed in admin, with their hours and leave (#67).
@admin.register(Doctor)
class DoctorAdmin(SimpleHistoryAdmin):
    list_display = ["id", "first_name", "last_name", "specialization", "user"]
    search_fields = ["id", "first_name", "last_name", "user__username"]
    history_list_display = ["id", "professional_title", "stamp_code"]
    inlines = [WorkingHoursInline, LeaveInline]


@admin.register(WorkingHours)
class WorkingHoursAdmin(SimpleHistoryAdmin):
    list_display = ["doctor", "weekday", "start", "end"]
    list_filter = ["doctor", "weekday"]
    history_list_display = ["weekday", "start", "end"]


@admin.register(Leave)
class LeaveAdmin(SimpleHistoryAdmin):
    list_display = ["doctor", "start_date", "end_date", "reason"]
    list_filter = ["doctor"]
    date_hierarchy = "start_date"
    history_list_display = ["start_date", "end_date"]


@admin.register(Room)
class RoomAdmin(SimpleHistoryAdmin):
    list_display = ["id", "name", "location", "room_type"]
    search_fields = ["name"]
    list_filter = ["room_type"]
    history_list_display = ["name", "location", "room_type"]


class BedInline(admin.TabularInline):
    model = Bed
    extra = 1


@admin.register(Bed)
class BedAdmin(SimpleHistoryAdmin):
    list_display = ["id", "label", "room"]
    search_fields = ["label", "room__name"]
    list_filter = ["room"]
    history_list_display = ["label"]


@admin.register(Admission)
class AdmissionAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = [
        "id",
        "patient",
        "doctor",
        "bed",
        "admission_date",
        "discharge_date",
    ]
    search_fields = ["patient__first_name", "patient__last_name"]
    list_filter = ["admission_date"]
    history_list_display = ["admission_date", "discharge_date"]


@admin.register(ConsultationCode)
class ConsultationCodeAdmin(SimpleHistoryAdmin):
    list_display = ["code", "description", "fixed_cost"]
    search_fields = ["code", "description"]
    history_list_display = ["description", "fixed_cost"]


@admin.register(Bill)
class BillAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = [
        "invoice_number",
        "patient",
        "consultation_code",
        "visit",
        "admission",
        "additional_cost",
        "currency",
        "status",
        "payment_method",
        "paid_at",
        "created_at",
    ]
    search_fields = [
        "patient__first_name",
        "patient__last_name",
        "consultation_code__code",
    ]
    list_filter = ["status", "payment_method", "currency", "created_at"]
    readonly_fields = ["invoice_number"]
    history_list_display = ["status", "payment_method", "additional_cost", "created_at"]

    @staticmethod
    def _saved_status(obj):
        # Use the stored status: on a failed POST, obj already holds form input.
        if obj is None or obj.pk is None:
            return None
        return Bill.objects.filter(pk=obj.pk).values_list("status", flat=True).first()

    def get_readonly_fields(self, request, obj=None):
        # Paid bills can only be cancelled; cancelled bills are final (#68).
        status = self._saved_status(obj)
        if status and status != Bill.STATUS_UNPAID:
            editable = {"status"} if status == Bill.STATUS_PAID else set()
            return [
                f.name
                for f in self.model._meta.concrete_fields
                if f.name not in editable and not f.primary_key
            ]
        return super().get_readonly_fields(request, obj)

    def has_delete_permission(self, request, obj=None):
        status = self._saved_status(obj)
        if status and status != Bill.STATUS_UNPAID:
            return False
        return super().has_delete_permission(request, obj)


@admin.register(InvoiceCounter)
class InvoiceCounterAdmin(SimpleHistoryAdmin):
    """Read-only: editing the counter could make invoice numbers repeat."""

    list_display = ["name", "last_value"]
    readonly_fields = ["name", "last_value"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class MedicationEntryInline(admin.TabularInline):
    model = MedicationEntry
    extra = 1


@admin.register(MedicationPlan)
class MedicationPlanAdmin(SimpleHistoryAdmin):
    list_display = ["id", "patient", "created_at"]
    search_fields = ["patient__first_name", "patient__last_name"]
    inlines = [MedicationEntryInline]
    history_list_display = ["created_at"]


@admin.register(MedicationEntry)
class MedicationEntryAdmin(SimpleHistoryAdmin):
    list_display = ["id", "plan", "quantity", "frequency"]
    search_fields = ["plan__patient__first_name", "plan__patient__last_name"]
    history_list_display = ["quantity", "frequency"]


@admin.register(Encounter)
class EncounterAdmin(SimpleHistoryAdmin):
    list_display = [
        "id",
        "encounter_type",
        "room",
        "bed",
        "patient",
        "doctor",
        "start_time",
        "end_time",
    ]
    list_filter = ["encounter_type", "room", "doctor"]
    search_fields = ["patient__first_name", "patient__last_name", "room__name"]
    history_list_display = ["start_time", "end_time", "room"]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["user", "action", "path", "status_code", "timestamp"]
    list_filter = ["action", "status_code", "timestamp"]
    search_fields = ["user__email", "path"]
    readonly_fields = ["user", "action", "path", "status_code", "timestamp"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Investigation)
class InvestigationAdmin(SimpleHistoryAdmin):
    """Read-only: studies change only through the visit page, and are never deleted."""

    list_display = ["id", "kind", "status", "visit", "requested_at"]
    list_filter = ["kind", "status"]
    history_list_display = ["status"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ECGReport)
class ECGReportAdmin(InvestigationAdmin):
    list_display = ["id", "study", "reporting_doctor", "created_at", "released_at"]
    list_filter = []
    history_list_display = ["released_at"]


@admin.register(Allergy)
class AllergyAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = ["id", "patient", "severity", "recorded_on"]
    list_filter = ["severity"]
    search_fields = ["patient__first_name", "patient__last_name"]
    history_list_display = ["severity"]


@admin.register(DiagnosisCode)
class DiagnosisCodeAdmin(SimpleHistoryAdmin):
    list_display = ["code", "name_en", "name_ro", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["code", "name_en", "name_ro"]
    history_list_display = ["name_en", "is_active"]


@admin.register(Diagnosis)
class DiagnosisAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = ["id", "patient", "code", "status", "onset_date"]
    list_filter = ["status"]
    search_fields = ["patient__first_name", "patient__last_name", "code__code"]
    autocomplete_fields = ["code"]
    raw_id_fields = ["patient", "visit", "admission"]
    history_list_display = ["code", "status"]


@admin.register(ClinicProfile)
class ClinicProfileAdmin(SimpleHistoryAdmin):
    readonly_fields = ("preview",)

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not ClinicProfile.objects.exists()

    @admin.display(description=_("Saved header preview"))
    def preview(self, obj):
        return render_to_string("includes/clinic_header.html", ClinicProfile.header_context())


@admin.register(ClinicalMeasurement)
class ClinicalMeasurementAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = [
        "id",
        "patient",
        "measured_at",
        "sequence",
        "systolic_bp",
        "diastolic_bp",
        "heart_rate",
        "spo2",
        "weight_kg",
    ]
    search_fields = ["patient__first_name", "patient__last_name"]
    list_filter = ["measured_at"]
    history_list_display = ["measured_at", "sequence"]
