from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import RegistrationToken


@admin.register(RegistrationToken)
class RegistrationTokenAdmin(admin.ModelAdmin):
    list_display = ('email', 'token', 'is_used', 'created_at', 'created_by')
    list_filter = ('is_used',)
    search_fields = ('email',)
    readonly_fields = ('token', 'created_at', 'created_by')

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

