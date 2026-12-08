
from django.contrib.auth import get_user_model
from django.db import models
from django.utils.translation import gettext_lazy as _


class AuditLog(models.Model):
    """
    Immutable audit trail for HIPAA compliance.
    Tracks all Patient and Visit access with user, timestamp, and action.
    """

    ACTION_CHOICES = [
        ("GET", _("Read")),
        ("POST", _("Create")),
        ("PUT", _("Update")),
        ("DELETE", _("Delete")),
        ("PATCH", _("Partial Update")),
    ]

    user = models.ForeignKey(get_user_model(), on_delete=models.PROTECT)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    path = models.CharField(max_length=255)
    status_code = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["-timestamp"]),
            models.Index(fields=["user", "-timestamp"]),
        ]

    def __str__(self):
        return f"{self.user} - {self.action} - {self.path} - {self.timestamp}"
