from django.contrib import admin
from .models import Patient, Visit, AuditLog, Doctor, Room, Bed, Admission
from simple_history.admin import SimpleHistoryAdmin


@admin.register(Patient)
class PatientAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'firstname', 'lastname', 'dateofbirth', 'computed_age']
    search_fields = ['id']
    history_list_display = ['registration_date']


@admin.register(Visit)
class VisitAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'patientnumber', 'visitdatetime', 'duration', 'creationdate', 'doctor']
    search_fields = ['patientnumber__id']
    history_list_display = ['visitdatetime', 'duration', 'creationdate']

# Doctor model is only managed in admin
@admin.register(Doctor)
class DoctorAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'firstname', 'lastname', 'specialization']
    search_fields = ['id']
    history_list_display = ['id']


@admin.register(Room)
class RoomAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'number', 'location', 'room_type']
    search_fields = ['number']
    list_filter = ['room_type']
    history_list_display = ['number', 'location', 'room_type']


class BedInline(admin.TabularInline):
    model = Bed
    extra = 1


@admin.register(Bed)
class BedAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'label', 'room']
    search_fields = ['label', 'room__number']
    list_filter = ['room']
    history_list_display = ['label']


@admin.register(Admission)
class AdmissionAdmin(SimpleHistoryAdmin):
    list_display = ['id', 'patient', 'doctor', 'bed', 'admission_date', 'discharge_date']
    search_fields = ['patient__firstname', 'patient__lastname']
    list_filter = ['admission_date']
    history_list_display = ['admission_date', 'discharge_date']


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'action', 'path', 'status_code', 'timestamp']
    list_filter = ['action', 'status_code', 'timestamp']
    search_fields = ['user__email', 'path']
    readonly_fields = ['user', 'action', 'path', 'status_code', 'timestamp']
    
    def has_add_permission(self, request):
        # Prevent manual creation of audit logs
        return False
    
    def has_delete_permission(self, request, obj=None):
        # Prevent deletion of audit logs (immutable trail)
        return False
