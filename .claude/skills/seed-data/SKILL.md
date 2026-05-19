---
description: Populate a fresh development database with synthetic (non-PHI) records covering all core domain models — Patient, Doctor, Room, Bed, Visit, Admission, ConsultationCode, and Bill. Also covers superuser creation and fixture dump/load.
when_to_use: Use when setting up a new development environment, after resetting the database, or when asked to "seed data", "create test data", "add dev fixtures", or "populate the database". Never use real patient data.
allowed-tools: Bash, Read
---

# Seed Development Data

Create realistic but entirely synthetic patient and clinical records for local development. Never use real patient data.

## Prerequisites

```bash
export FIELD_ENCRYPTION_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
cd /home/user/cardiologydesk/cardiologydesk
python manage.py migrate
```

## Create a dev superuser (one-time)

```bash
python manage.py createsuperuser
# or non-interactively:
DJANGO_SUPERUSER_PASSWORD=devpass python manage.py createsuperuser \
  --username admin --email admin@example.com --noinput
```

## Django shell seed script

Open the shell:
```bash
python manage.py shell
```

Paste this block to create one of each core record:
```python
from registryform.models import Patient, Doctor, Room, Bed, Visit, Admission, ConsultationCode, Bill
from django.utils import timezone
import datetime

# Doctor
doc = Doctor.objects.create(firstname='Alice', lastname='Hartley', specialization='Cardiologist')

# Ward room + bed
room = Room.objects.create(name='Ward A', location='Floor 2', room_type='ward')
bed  = Bed.objects.create(label='A1', room=room)

# Examination room
exam_room = Room.objects.create(name='Exam 1', location='Floor 1', room_type='examination')

# Patient (synthetic — NOT real PHI)
patient = Patient.objects.create(
    firstname='Jane',
    lastname='Sample',
    medicalhistory='Hypertension, managed with lisinopril.',
    dateofbirth=datetime.date(1970, 6, 15),
)

# ConsultationCode
code = ConsultationCode.objects.create(code='C001', description='Initial cardiology consult', fixed_cost='250.00')

# Visit
visit = Visit.objects.create(
    patientnumber=patient,
    details='Routine 6-month follow-up. BP 130/80.',
    visitdatetime=timezone.now(),
    duration=30,
    doctor=doc,
    room=exam_room,
)

# Admission
admission = Admission.objects.create(
    patient=patient,
    doctor=doc,
    bed=bed,
    admission_date=timezone.now().date(),
    reason='Observation after arrhythmia episode.',
)

# Bill linked to visit
bill = Bill.objects.create(
    patient=patient,
    visit=visit,
    consultation_code=code,
    additional_cost='50.00',
)

print('Seed complete.')
print(f'  Patient pk={patient.pk}, Visit pk={visit.pk}, Admission pk={admission.pk}, Bill pk={bill.pk}')
```

## Load from a fixture file (optional)

If you have a `fixtures/dev_seed.json`:
```bash
python manage.py loaddata fixtures/dev_seed.json
```

To dump the current dev DB state as a fixture:
```bash
python manage.py dumpdata registryform --natural-foreign --indent 2 > fixtures/dev_seed.json
```

## PHI reminder
- All names, dates, and clinical notes in seed data must be clearly fictional.
- Never commit a fixture that was exported from a production or staging database.
- The `FIELD_ENCRYPTION_KEY` used for seed data is not the production key — keep them separate.
