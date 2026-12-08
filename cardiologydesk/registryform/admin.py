from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    Admission,
    AuditLog,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Doctor,
    Encounter,
    InvoiceCounter,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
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
    list_display = ["id", "firstname", "lastname", "dateofbirth", "computed_age"]
    search_fields = ["id"]
    history_list_display = ["registration_date"]


@admin.register(Visit)
class VisitAdmin(CreatedByAdminMixin, SimpleHistoryAdmin):
    list_display = [
        "id",
        "patientnumber",
        "visitdatetime",
        "duration",
        "creationdate",
        "doctor",
        "status",
    ]
    search_fields = ["patientnumber__id"]
    list_filter = ["status"]
    history_list_display = ["status", "visitdatetime", "duration", "creationdate"]


# Doctor model is only managed in admin
@admin.register(Doctor)
class DoctorAdmin(SimpleHistoryAdmin):
    list_display = ["id", "firstname", "lastname", "specialization", "user"]
    search_fields = ["id", "firstname", "lastname", "user__username"]
    history_list_display = ["id"]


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
    search_fields = ["patient__firstname", "patient__lastname"]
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
        "patient__firstname",
        "patient__lastname",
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
    search_fields = ["patient__firstname", "patient__lastname"]
    inlines = [MedicationEntryInline]
    history_list_display = ["created_at"]


@admin.register(MedicationEntry)
class MedicationEntryAdmin(SimpleHistoryAdmin):
    list_display = ["id", "plan", "quantity", "frequency"]
    search_fields = ["plan__patient__firstname", "plan__patient__lastname"]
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
    search_fields = ["patient__firstname", "patient__lastname", "room__name"]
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
    search_fields = ["patient__firstname", "patient__lastname"]
    list_filter = ["measured_at"]
    history_list_display = ["measured_at", "sequence"]
