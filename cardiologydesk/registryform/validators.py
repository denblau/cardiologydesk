from datetime import date

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


def cnp_birth_date(value):
    centuries = {"1": 1900, "2": 1900, "3": 1800, "4": 1800, "5": 2000, "6": 2000}
    century = centuries.get(value[0])
    if century is None:
        return None
    return date(century + int(value[1:3]), int(value[3:5]), int(value[5:7]))


def validate_cnp(value):
    error = ValidationError(_("Enter a valid Romanian personal identification number (CNP)."), code="invalid")
    if len(value) != 13 or not value.isascii() or not value.isdigit() or value[0] not in "123456789":
        raise error
    try:
        if value[0] in "123456":
            cnp_birth_date(value)
        else:
            # The century is not encoded for these identifiers.
            date(2000 + int(value[1:3]), int(value[3:5]), int(value[5:7]))
    except ValueError:
        raise error from None
    county = int(value[7:9])
    if county not in (*range(1, 47), 51, 52, 99) or value[9:12] == "000":
        raise error
    remainder = sum(int(digit) * int(weight) for digit, weight in zip(value[:12], "279146358279", strict=True)) % 11
    if int(value[12]) != (1 if remainder == 10 else remainder):
        raise error
