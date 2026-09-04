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
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)


@admin.register(Patient)
class PatientAdmin(SimpleHistoryAdmin):
    list_display = ["id", "firstname", "lastname", "dateofbirth", "computed_age"]
    search_fields = ["id"]
    history_list_display = ["registration_date"]


@admin.register(Visit)
class VisitAdmin(SimpleHistoryAdmin):
    list_display = [
        "id",
        "patientnumber",
        "visitdatetime",
        "duration",
        "creationdate",
        "doctor",
    ]
    search_fields = ["patientnumber__id"]
    history_list_display = ["visitdatetime", "duration", "creationdate"]


# Doctor model is only managed in admin
@admin.register(Doctor)
class DoctorAdmin(SimpleHistoryAdmin):
    list_display = ["id", "firstname", "lastname", "specialization"]
    search_fields = ["id"]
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
class AdmissionAdmin(SimpleHistoryAdmin):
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
class BillAdmin(SimpleHistoryAdmin):
    list_display = [
        "id",
        "patient",
        "consultation_code",
        "visit",
        "admission",
        "additional_cost",
        "created_at",
    ]
    search_fields = [
        "patient__firstname",
        "patient__lastname",
        "consultation_code__code",
    ]
    list_filter = ["created_at"]
    history_list_display = ["additional_cost", "created_at"]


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
class ClinicalMeasurementAdmin(SimpleHistoryAdmin):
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
