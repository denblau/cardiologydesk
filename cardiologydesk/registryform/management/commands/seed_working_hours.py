from datetime import time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from registryform.models import Doctor, Weekday, WorkingHours

DEFAULT_DAYS = (
    Weekday.MONDAY, Weekday.TUESDAY, Weekday.WEDNESDAY, Weekday.THURSDAY, Weekday.FRIDAY,
)


class Command(BaseCommand):
    help = (
        "Give every doctor who has no working hours yet the default week "
        "(Monday to Friday, 08:00-16:00 unless --start/--end say otherwise). "
        "Doctors who already have hours are left alone (#67)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--start", default="08:00", help="Start of the day, HH:MM.")
        parser.add_argument("--end", default="16:00", help="End of the day, HH:MM.")

    def handle(self, *args, start, end, **options):
        try:
            start_time, end_time = time.fromisoformat(start), time.fromisoformat(end)
        except ValueError as exc:
            raise CommandError("Use HH:MM for --start and --end.") from exc
        if start_time >= end_time:
            raise CommandError("--start must be before --end.")

        doctors = Doctor.objects.filter(working_hours__isnull=True).order_by("last_name", "pk")
        with transaction.atomic():
            for doctor in doctors:
                for day in DEFAULT_DAYS:
                    WorkingHours.objects.create(
                        doctor=doctor, weekday=day, start=start_time, end=end_time
                    )
                self.stdout.write(f"{doctor}: {start_time:%H:%M}-{end_time:%H:%M}, Monday to Friday")
        count = len(doctors)
        self.stdout.write(self.style.SUCCESS(f"Added working hours for {count} doctor(s)."))
