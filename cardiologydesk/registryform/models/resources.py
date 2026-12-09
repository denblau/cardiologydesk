
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords


class Doctor(models.Model):
    CATEGORY_CHOICES = [("General", _("General")), ("Cardiologist", _("Cardiologist"))]

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    specialization = models.CharField(
        max_length=100, choices=CATEGORY_CHOICES, default="General"
    )
    # Optional: doctors without a login, and accounts that aren't doctors
    # (e.g. receptionists), are both valid (#69).
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctor_profile",
        verbose_name=_("User account"),
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"Dr. {self.first_name} {self.last_name}"


class Room(models.Model):
    ROOM_TYPE_CHOICES = [
        ("examination", _("Examination")),
        ("ward", _("Ward")),
    ]

    name = models.CharField(max_length=100)
    location = models.CharField(max_length=200, blank=True)
    room_type = models.CharField(
        max_length=20, choices=ROOM_TYPE_CHOICES, default="examination"
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"{self.room_type} {self.name}"


class Bed(models.Model):
    label = models.CharField(max_length=100)
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        limit_choices_to={"room_type": "ward"},
        related_name="beds",
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"{self.label} ({self.room.name})"
