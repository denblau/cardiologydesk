"""Create a superuser if one with the given username does not exist.

Usage:
    python manage.py ensure_admin
    python manage.py ensure_admin --username admin --password admin --email admin@example.com

Defaults can be overridden with ADMIN_USERNAME, ADMIN_PASSWORD, ADMIN_EMAIL.
An existing user is never modified.
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create a superuser if it does not already exist."

    def add_arguments(self, parser):
        parser.add_argument("--username", default=os.environ.get("ADMIN_USERNAME", "admin"))
        parser.add_argument("--password", default=os.environ.get("ADMIN_PASSWORD", "admin"))
        parser.add_argument("--email", default=os.environ.get("ADMIN_EMAIL", "admin@example.com"))

    def handle(self, *args, **opts):
        User = get_user_model()
        if User.objects.filter(username=opts["username"]).exists():
            self.stdout.write(f"User '{opts['username']}' already exists; nothing to do.")
            return
        User.objects.create_superuser(
            username=opts["username"], email=opts["email"], password=opts["password"]
        )
        self.stdout.write(self.style.SUCCESS(f"Created superuser '{opts['username']}'."))
