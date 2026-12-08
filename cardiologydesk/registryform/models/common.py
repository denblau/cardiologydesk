from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext_lazy as _


def created_by_field():
    """Who created the record (#69). Attribution only, not permissions.

    Points at the user account, not a Doctor: receptionists without a Doctor
    record also book visits and admissions.
    """
    return models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="+",
        verbose_name=_("Created by"),
    )


def _ensure_datetime(val):
    if isinstance(val, str):
        return parse_datetime(val)
    return val


def _format_local(value, fmt="%Y-%m-%d %H:%M"):
    """Format a datetime in the configured local time zone (settings.TIME_ZONE)."""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime(fmt)


def _compute_admission_dates(admission_date, discharge_date, duration, default_hours=12):
    """Return (discharge_date, duration) with one auto-computed from the other if missing."""
    if not admission_date:
        return discharge_date, duration
    adm = _ensure_datetime(admission_date)
    dis = _ensure_datetime(discharge_date) if discharge_date else None
    if not adm:
        return discharge_date, duration
    if dis and not duration:
        duration = max(1, round((dis - adm).total_seconds() / 3600))
    elif duration and not dis:
        dis = adm + timedelta(hours=duration)
    elif not dis and not duration:
        duration = default_hours
        dis = adm + timedelta(hours=default_hours)
    return dis, duration
