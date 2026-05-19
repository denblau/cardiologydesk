---
description: Django debugging reference for cardiologydesk — interactive shell setup with model imports, SQL query logging, encrypted field inspection, audit log queries, URL resolution, 500 error reproduction, and dev database reset.
when_to_use: Use when diagnosing unexpected behaviour, a 500 error, a failing query, an encryption issue, or a routing problem. Also use when asked to "open the shell", "inspect queries", "debug [feature]", or "reset the dev database".
allowed-tools: Bash, Read
---

# Debug Django

Common debugging tasks for the cardiologydesk Django project.

## Environment setup

```bash
cd /home/user/cardiologydesk/cardiologydesk
export FIELD_ENCRYPTION_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
```

## Django shell with useful imports

```bash
python manage.py shell
```

```python
# Useful imports for interactive debugging
from registryform.models import Patient, Doctor, Room, Bed, Visit, Admission, ConsultationCode, Bill, AuditLog
from accounts.models import CustomUser
from django.contrib.auth import get_user_model
from django.test import RequestFactory, Client
from django.urls import reverse
from django.utils import timezone

User = get_user_model()
c = Client()
```

## Inspect a queryset and its SQL

```python
qs = Patient.objects.filter(lastname='Smith')
print(qs.query)          # raw SQL
print(qs.explain())      # query plan (SQLite)
```

## Enable SQL query logging

```python
import logging
import django.db
django.db.reset_queries()
django.db.connection.force_debug_cursor = True
logging.getLogger('django.db.backends').setLevel(logging.DEBUG)
```

Or add to `settings.py` temporarily:
```python
LOGGING = {
    'version': 1,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'loggers': {'django.db.backends': {'handlers': ['console'], 'level': 'DEBUG'}},
}
```

## Check pending migrations

```bash
python manage.py showmigrations
python manage.py migrate --check
```

## Reproduce a 500 error in the shell

```python
from django.test import Client
c = Client()
c.login(username='admin', password='devpass')
response = c.get('/visits/')
print(response.status_code)
# If 500, check:
import traceback
# Run with DEBUG=True and read the traceback in the response or server log
```

## Inspect encrypted field values

```python
p = Patient.objects.first()
print(repr(p.medicalhistory))   # decrypted Python value
print(repr(p.dateofbirth))      # decrypted date object

# Raw encrypted bytes (bypass decryption) — only for debugging encryption issues
from django.db import connection
with connection.cursor() as cur:
    cur.execute('SELECT medicalhistory FROM registryform_patient WHERE id = %s', [p.pk])
    print(cur.fetchone())
```

## Check audit log entries

```python
from registryform.models import AuditLog
AuditLog.objects.order_by('-timestamp')[:10].values('user', 'action', 'path', 'status_code', 'timestamp')
```

## Run the dev server with verbose output

```bash
python manage.py runserver --verbosity 2
```

## Reset the dev database (destructive — dev only)

```bash
# Delete and recreate SQLite db
rm db.sqlite3
python manage.py migrate
DJANGO_SUPERUSER_PASSWORD=devpass python manage.py createsuperuser \
  --username admin --email admin@example.com --noinput
```

## Check which URL a path resolves to

```python
from django.urls import resolve
resolve('/patient/edit/1/')
# ResolverMatch(func=..., args=(), kwargs={'pk': '1'}, url_name='patient_edit')
```

## Template rendering debug

Add to any template temporarily:
```html
{{ request.user }} | {{ request.user.is_authenticated }}
{% debug %}
```
Remove before committing.
