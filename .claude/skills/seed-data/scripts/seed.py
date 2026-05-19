"""
Run from cardiologydesk/: python manage.py shell < ../.claude/commands/seed-data/scripts/seed.py
All records are entirely fictional — no real PHI.
"""
import datetime
from django.utils import timezone
from registryform.models import (
    Patient, Doctor, Room, Bed, Visit, Admission, ConsultationCode, Bill
)

doc = Doctor.objects.create(firstname='Alice', lastname='Hartley', specialization='Cardiologist')

ward = Room.objects.create(name='Ward A', location='Floor 2', room_type='ward')
bed  = Bed.objects.create(label='A1', room=ward)
exam = Room.objects.create(name='Exam 1', location='Floor 1', room_type='examination')

patient = Patient.objects.create(
    firstname='Jane',
    lastname='Sample',
    medicalhistory='Hypertension, managed with lisinopril.',
    dateofbirth=datetime.date(1970, 6, 15),
)

code = ConsultationCode.objects.create(
    code='C001', description='Initial cardiology consult', fixed_cost='250.00'
)

visit = Visit.objects.create(
    patientnumber=patient,
    details='Routine 6-month follow-up. BP 130/80.',
    visitdatetime=timezone.now(),
    duration=30,
    doctor=doc,
    room=exam,
)

admission = Admission.objects.create(
    patient=patient,
    doctor=doc,
    bed=bed,
    admission_date=timezone.now().date(),
    reason='Observation after arrhythmia episode.',
)

bill = Bill.objects.create(
    patient=patient,
    visit=visit,
    consultation_code=code,
    additional_cost='50.00',
)

print('Seed complete.')
print(f'  Patient pk={patient.pk}  Visit pk={visit.pk}  Admission pk={admission.pk}  Bill pk={bill.pk}')
