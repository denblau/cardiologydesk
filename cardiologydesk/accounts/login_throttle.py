"""
Failed-login recording and lockout (#90).

After LOCKOUT_THRESHOLD failed logins within LOCKOUT_PERIOD, further logins
for that account are refused without checking the password until
LOCKOUT_PERIOD has passed since the last attempt. Attempts are counted per
account, so trying the username and the email address share one count, and
per entered name when it matches no account, so the lockout message does not
reveal which accounts exist. A successful login starts the count again.

Attempts are stored in FailedLoginAttempt (database, not cache) so every
gunicorn worker sees the same count.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_ipv46_address
from django.utils import timezone

from .models import FailedLoginAttempt

LOCKOUT_THRESHOLD = 5
LOCKOUT_PERIOD = timedelta(minutes=15)


def resolve_user(identifier):
    """Return the account a username or email address belongs to, or None."""
    User = get_user_model()
    user = User.objects.filter(**{User.USERNAME_FIELD: identifier}).first()
    if user is None and '@' in identifier:
        user = User.objects.filter(email__iexact=identifier).first()
    return user


def recent_failures(identifier, user):
    since = timezone.now() - LOCKOUT_PERIOD
    attempts = FailedLoginAttempt.objects.filter(timestamp__gt=since)
    if user is None:
        return attempts.filter(user__isnull=True, username__iexact=identifier)
    if user.last_login and user.last_login > since:
        attempts = attempts.filter(timestamp__gt=user.last_login)
    return attempts.filter(user=user)


def is_locked_out(identifier, user):
    return recent_failures(identifier, user).count() >= LOCKOUT_THRESHOLD


def client_ip(request):
    """
    Best-effort client address, for the record only (never for decisions).

    On Railway, REMOTE_ADDR is the proxy; the proxy appends the client address
    to X-Forwarded-For, so the last entry is the one it saw.
    """
    if request is None:
        return None
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    address = forwarded.split(',')[-1].strip() if forwarded else request.META.get('REMOTE_ADDR', '')
    try:
        validate_ipv46_address(address)
    except ValidationError:
        return None
    return address


def record_failure(request, identifier, user):
    return FailedLoginAttempt.objects.create(
        username=identifier[:254],
        user=user,
        ip_address=client_ip(request),
    )
