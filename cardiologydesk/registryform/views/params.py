
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.http import url_has_allowed_host_and_scheme

# Largest primary key the database can hold (64-bit BigAutoField).
_MAX_PK = 2**63 - 1


def _parse_positive_int(value):
    """Return value as an int in 1.._MAX_PK, or None for anything else.

    isdecimal() rather than isdigit(): isdigit() accepts characters such as
    "²" that int() rejects. The upper bound keeps oversized numbers from
    overflowing the database integer in a filter (#93).
    """
    value = (value or "").strip()
    if value.isdecimal():
        number = int(value)
        if 0 < number <= _MAX_PK:
            return number
    return None


def _query_id(request, name):
    """Read an object ID from the query string; malformed values give None (#93).

    Use this for every ID taken from request.GET; never pass the raw value
    to a queryset filter.
    """
    return _parse_positive_int(request.GET.get(name))


def _query_flag(request, name):
    """Read an on/off checkbox from the query string: "1", "on" or "true" mean on."""
    return request.GET.get(name, "").strip().lower() in ("1", "on", "true")


def _parse_query_datetime(value):
    """Parse an ISO datetime query param; naive values are local (settings.TIME_ZONE)."""
    if not value:
        return None
    try:
        parsed = parse_datetime(value)
    except ValueError:
        return None
    if parsed and timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed)
    return parsed


def _parse_query_date(value):
    """Parse an ISO date query param; invalid dates such as 2026-02-30 give None (#93)."""
    try:
        return parse_date(value or "")
    except ValueError:
        return None


def _safe_url(request, url, default):
    """`url` if it is a page on this site, else `default`."""
    if url and url_has_allowed_host_and_scheme(
        url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return url
    return default


def _next_url(request, default):
    """The POSTed `next` page if it is on this site, else `default` (a URL)."""
    return _safe_url(request, request.POST.get("next", ""), default)


def _query_next_url(request, default):
    """The `?next=` page if it is on this site, else `default` (a URL)."""
    return _safe_url(request, request.GET.get("next", ""), default)
