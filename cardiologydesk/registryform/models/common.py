from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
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


VISIT_DEFAULT_DURATION = 30
ADMISSION_DEFAULT_DURATION = 12


def local_day_range(day):
    start = timezone.make_aware(datetime.combine(day, time.min))
    end = timezone.make_aware(datetime.combine(day + timedelta(days=1), time.min))
    return start, end


def _format_local(value, fmt="%Y-%m-%d %H:%M"):
    """Format a datetime in the configured local time zone (settings.TIME_ZONE)."""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime(fmt)


def _format_end(start, end):
    """Format the end of a time range: time only on the same local day, else date and time."""
    same_day = timezone.localtime(start).date() == timezone.localtime(end).date()
    return _format_local(end, "%H:%M" if same_day else "%Y-%m-%d %H:%M")


def compute_admission_dates(admission_date, discharge_date, duration):
    """Return (discharge_date, duration) with one auto-computed from the other if missing."""
    if not admission_date:
        return discharge_date, duration
    adm = admission_date
    dis = discharge_date
    if not adm:
        return discharge_date, duration
    if dis and not duration:
        duration = max(1, round((dis - adm).total_seconds() / 3600))
    elif duration and not dis:
        dis = adm + timedelta(hours=duration)
    elif not dis and not duration:
        duration = ADMISSION_DEFAULT_DURATION
        dis = adm + timedelta(hours=duration)
    return dis, duration
