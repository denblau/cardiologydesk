
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords


class Doctor(models.Model):
    CATEGORY_CHOICES = [("General", _("General")), ("Cardiologist", _("Cardiologist"))]

    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    specialization = models.CharField(
        max_length=100, choices=CATEGORY_CHOICES, default="General"
    )
    professional_title = models.CharField(_("Professional title or grade"), max_length=150, blank=True)
    stamp_code = models.CharField(_("Stamp code"), max_length=100, blank=True)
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

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def __str__(self):
        return f"Dr. {self.full_name}"


class RoomQuerySet(models.QuerySet):
    def examination(self):
        return self.filter(room_type=Room.RoomType.EXAMINATION).order_by("name")

    def wards(self):
        return self.filter(room_type=Room.RoomType.WARD).order_by("name")


class Room(models.Model):
    class RoomType(models.TextChoices):
        EXAMINATION = "examination", _("Examination")
        WARD = "ward", _("Ward")

    ROOM_TYPE_CHOICES = RoomType.choices

    name = models.CharField(max_length=100)
    location = models.CharField(max_length=200, blank=True)
    room_type = models.CharField(
        max_length=20, choices=RoomType.choices, default=RoomType.EXAMINATION
    )

    objects = RoomQuerySet.as_manager()
    history = HistoricalRecords()

    def __str__(self):
        return self.name


class Bed(models.Model):
    label = models.CharField(max_length=100)
    room = models.ForeignKey(
        Room,
        on_delete=models.CASCADE,
        limit_choices_to={"room_type": Room.RoomType.WARD},
        related_name="beds",
    )

    history = HistoricalRecords()

    def __str__(self):
        return f"{self.label} ({self.room.name})"


class Weekday(models.IntegerChoices):
    # Python's date.weekday() numbering, so a visit's day maps directly.
    MONDAY = 0, _("Monday")
    TUESDAY = 1, _("Tuesday")
    WEDNESDAY = 2, _("Wednesday")
    THURSDAY = 3, _("Thursday")
    FRIDAY = 4, _("Friday")
    SATURDAY = 5, _("Saturday")
    SUNDAY = 6, _("Sunday")


class WorkingHours(models.Model):
    """One block of a doctor's weekly hours (#67); a day can have several.

    A doctor with no blocks at all has no restriction, so bookings keep
    working until the clinic enters hours.
    """

    doctor = models.ForeignKey(
        Doctor, on_delete=models.CASCADE, related_name="working_hours", verbose_name=_("Doctor")
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices, verbose_name=_("Day"))
    start = models.TimeField(verbose_name=_("From"))
    end = models.TimeField(verbose_name=_("To"))

    history = HistoricalRecords()

    class Meta:
        ordering = ["doctor", "weekday", "start"]
        verbose_name = _("Working hours")
        verbose_name_plural = _("Working hours")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start__lt=models.F("end")), name="working_hours_start_before_end"
            ),
        ]

    def __str__(self):
        return f"{self.doctor} – {self.get_weekday_display()} {self.time_range}"

    @property
    def time_range(self):
        return f"{self.start:%H:%M}–{self.end:%H:%M}"

    def clean(self):
        super().clean()
        if self.start and self.end and self.start >= self.end:
            raise ValidationError({"end": _("The end must be after the start.")})
        if self.doctor_id and self.weekday is not None and self.start and self.end:
            overlapping = WorkingHours.objects.filter(
                doctor_id=self.doctor_id, weekday=self.weekday,
                start__lt=self.end, end__gt=self.start,
            ).exclude(pk=self.pk)
            if overlapping.exists():
                raise ValidationError(
                    _("This overlaps another block of hours on the same day.")
                )


class Leave(models.Model):
    """Days a doctor is away (#67): no visits can be booked with them."""

    doctor = models.ForeignKey(
        Doctor, on_delete=models.CASCADE, related_name="leaves", verbose_name=_("Doctor")
    )
    start_date = models.DateField(verbose_name=_("First day"))
    end_date = models.DateField(verbose_name=_("Last day"))
    reason = models.CharField(
        max_length=100, blank=True, default="", verbose_name=_("Reason"),
        help_text=_("Shown to staff, e.g. Holiday or Conference."),
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["doctor", "-start_date"]
        verbose_name = _("Leave")
        verbose_name_plural = _("Leave")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_date__lte=models.F("end_date")),
                name="leave_start_not_after_end",
            ),
        ]

    def __str__(self):
        return f"{self.doctor} – {self.start_date} to {self.end_date}"

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValidationError({"end_date": _("The last day can't be before the first day.")})


def doctor_unavailable_reason(doctor, start_time, end_time):
    """Why `doctor` can't see a patient from `start_time` to `end_time`, or None (#67).

    Times are compared in the clinic's time zone. A visit must fit inside one
    block of the doctor's hours on its day and must not fall on their leave.
    """
    start = timezone.localtime(start_time)
    end = timezone.localtime(end_time)
    leave = doctor.leaves.filter(start_date__lte=end.date(), end_date__gte=start.date()).first()
    if leave:
        message = _("%(doctor)s is on leave from %(first)s to %(last)s.") % {
            "doctor": doctor,
            "first": date_format(leave.start_date, "SHORT_DATE_FORMAT"),
            "last": date_format(leave.end_date, "SHORT_DATE_FORMAT"),
        }
        return f"{message} ({leave.reason})" if leave.reason else message

    hours = list(doctor.working_hours.all())
    if not hours:
        return None
    day_name = Weekday(start.weekday()).label
    today = [block for block in hours if block.weekday == start.weekday()]
    if not today:
        return _("%(doctor)s doesn't work on %(day)s.") % {"doctor": doctor, "day": day_name}
    fits = end.date() == start.date() and any(
        block.start <= start.time() and end.time() <= block.end for block in today
    )
    if fits:
        return None
    return _(
        "%(doctor)s works %(hours)s on %(day)s; this visit runs %(start)s–%(end)s."
    ) % {
        "doctor": doctor,
        "hours": ", ".join(block.time_range for block in today),
        "day": day_name,
        "start": f"{start:%H:%M}",
        "end": f"{end:%H:%M}",
    }
