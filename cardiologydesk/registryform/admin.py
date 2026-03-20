from django.contrib import admin
from .models import Patient, Visit, AuditLog, Doctor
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
