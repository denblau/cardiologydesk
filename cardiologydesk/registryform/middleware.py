"""
Audit logging middleware for HIPAA compliance.
Logs all Patient and Visit access with user ID, timestamp, and action type.
"""

from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin

from .models import AuditLog


class AuditLoggingMiddleware(MiddlewareMixin):
    """
    Middleware to log all Patient and Visit data access.
    Tracks GET, POST, PUT, DELETE operations with user and timestamp.
    """

    def process_request(self, request):
        # Store request start time for audit logging
        request.audit_start_time = timezone.now()
        return None

    def process_response(self, request, response):
        # Log access to patient/visit endpoints
        if request.user.is_authenticated:
            path = request.path
            method = request.method
            user = request.user

            # Log all patient, visit, and admission operations
            if (
                "patient" in path
                or "visit" in path
                or "admission" in path
                or "measurement" in path
                or "encounter" in path
                or "bill" in path
                or "desk" in path
            ):
                AuditLog.objects.create(
                    user=user,
                    action=method,
                    path=path,
                    status_code=response.status_code,
                    timestamp=timezone.now(),
                )

        return response
