"""
Paste into: python manage.py shell
Gives a ready-to-use namespace for debugging cardiologydesk.
"""
from registryform.models import (
    Patient, Doctor, Room, Bed, Visit, Admission, ConsultationCode, Bill, AuditLog
)
from accounts.models import CustomUser
from django.contrib.auth import get_user_model
from django.test import RequestFactory, Client
from django.urls import reverse, resolve
from django.utils import timezone
import django.db

User = get_user_model()
c    = Client()

def sql_log_on():
    import logging
    django.db.reset_queries()
    django.db.connection.force_debug_cursor = True
    logging.getLogger('django.db.backends').setLevel(logging.DEBUG)

def recent_audit(n=10):
    return list(
        AuditLog.objects.order_by('-timestamp')[:n]
        .values('user', 'action', 'path', 'status_code', 'timestamp')
    )

print('Shell ready. Models, Client (c), sql_log_on(), recent_audit() available.')
