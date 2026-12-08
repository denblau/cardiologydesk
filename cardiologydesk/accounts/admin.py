from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import FailedLoginAttempt, RegistrationToken


@admin.register(RegistrationToken)
class RegistrationTokenAdmin(admin.ModelAdmin):
    list_display = ('email', 'token', 'is_used', 'created_at', 'expires_at', 'is_expired', 'created_by')
    list_filter = ('is_used',)
    search_fields = ('email',)
    readonly_fields = ('token', 'created_at', 'expires_at', 'created_by')

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description=_('expires at'))
    def expires_at(self, obj):
        return obj.expires_at if obj.created_at else None

    @admin.display(description=_('expired'), boolean=True)
    def is_expired(self, obj):
        return obj.is_expired


@admin.register(FailedLoginAttempt)
class FailedLoginAttemptAdmin(admin.ModelAdmin):
    """Read-only: failed logins are a security record (#90)."""

    list_display = ('timestamp', 'username', 'user', 'ip_address')
    list_filter = ('timestamp',)
    search_fields = ('username', 'ip_address')
    readonly_fields = ('timestamp', 'username', 'user', 'ip_address')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
