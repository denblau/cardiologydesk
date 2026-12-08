"""
Audit logging middleware for HIPAA compliance.

Logs every authenticated request to the registry's views with user ID,
timestamp, method, path and status code.

Logging is deny-by-default: any view defined in the ``registryform.views``
package (any of its modules) is audited unless its URL name is listed in ``AUDIT_EXEMPT_URL_NAMES``, so a new
view cannot be forgotten. Admin pages for registry models (which show PHI)
are audited too.
"""

from django.urls import reverse
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin

from .models import AuditLog

AUDITED_VIEW_PACKAGE = "registryform.views"

# Public pages that never show patient data. Keep this list short and
# deliberate: anything not listed here is audited.
AUDIT_EXEMPT_URL_NAMES = frozenset({"home", "about"})


def is_audited(request):
    """Return True if this request touches registry data and must be logged."""
    match = getattr(request, "resolver_match", None)
    if match is not None:
        view = getattr(match.func, "view_class", match.func)
        module = view.__module__
        if module == AUDITED_VIEW_PACKAGE or module.startswith(AUDITED_VIEW_PACKAGE + "."):
            return match.url_name not in AUDIT_EXEMPT_URL_NAMES
    admin_prefix = reverse("admin:app_list", kwargs={"app_label": "registryform"})
    return request.path.startswith(admin_prefix)


class AuditLoggingMiddleware(MiddlewareMixin):
    """
    Middleware to log all access to registry data.
    Tracks GET, POST, PUT, DELETE operations with user and timestamp.
    """

    def process_request(self, request):
        # Store request start time for audit logging
        request.audit_start_time = timezone.now()
        return None

    def process_response(self, request, response):
        if request.user.is_authenticated and is_audited(request):
            AuditLog.objects.create(
                user=request.user,
                action=request.method,
                path=request.path,
                status_code=response.status_code,
                timestamp=timezone.now(),
            )
        return response
