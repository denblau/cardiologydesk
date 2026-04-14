from datetime import date
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.contrib.auth import get_user_model
from simple_history.models import HistoricalRecords
from encrypted_model_fields.fields import EncryptedDateField, EncryptedIntegerField, EncryptedTextField

class Patient(models.Model):

    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    medicalhistory = EncryptedTextField(max_length=1000, null=True)
    dateofbirth = EncryptedDateField(null=True)
    registration_date = models.DateTimeField(default=timezone.now)
    
    history = HistoricalRecords()

    def __str__(self):
        return f'Patient {self.pk}  - {self.firstname} {self.lastname}'

    @property
    def computed_age(self):
        """Compute age in years from `dateofbirth` on demand.

        Returns int or None if `dateofbirth` is not set.
        """
        dob = self.dateofbirth
        if not dob:
            return None
        today = date.today()
        if hasattr(dob, 'date'):
            dob = dob.date()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

class Doctor(models.Model):

    CATEGORY_CHOICES = [
        ('General', _('General')),
        ('Cardiologist', _('Cardiologist'))
    ]

    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    specialization = models.CharField(max_length=100, null=True,choices=CATEGORY_CHOICES, default='General')
    
    history = HistoricalRecords()

    def __str__(self):
        return f'Dr. {self.firstname} {self.lastname}'


class Room(models.Model):

    ROOM_TYPE_CHOICES = [
        ('examination', _('Examination')),
        ('ward', _('Ward')),
    ]

    name = models.CharField(max_length=100)
    location = models.CharField(max_length=200, null=True, blank=True)
    room_type = models.CharField(max_length=20, choices=ROOM_TYPE_CHOICES, default='examination')

    history = HistoricalRecords()

    def __str__(self):
        return f'{self.room_type} {self.name}'


class Bed(models.Model):

    label = models.CharField(max_length=100)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, limit_choices_to={'room_type': 'ward'}, related_name='beds')

    history = HistoricalRecords()

    def __str__(self):
        return f'{self.label} ({self.room.name})'


class Visit(models.Model):

    patientnumber = models.ForeignKey(Patient, on_delete=models.CASCADE)
    details = EncryptedTextField(max_length=1000, null=True)
    creationdate = models.DateField(auto_now_add=True)
    visitdatetime = models.DateTimeField()
    duration = models.PositiveIntegerField(null=True, help_text=_('Duration in minutes'))
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True)
    
    history = HistoricalRecords()

    def __str__(self):
        return f'Visit {self.pk} for Patient {self.patientnumber.firstname} {self.patientnumber.lastname} on {self.visitdatetime}'


class Admission(models.Model):

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.SET_NULL, null=True)
    bed = models.ForeignKey(Bed, on_delete=models.SET_NULL, null=True)
    admission_date = models.DateTimeField()
    discharge_date = models.DateTimeField(null=True, blank=True)
    reason = EncryptedTextField(max_length=1000, null=True)
    notes = EncryptedTextField(max_length=2000, null=True, blank=True)

    history = HistoricalRecords()

    def __str__(self):
        return f'Admission {self.pk} - {self.patient.firstname} {self.patient.lastname}'


class AuditLog(models.Model):
    """
    Immutable audit trail for HIPAA compliance.
    Tracks all Patient and Visit access with user, timestamp, and action.
    """
    ACTION_CHOICES = [
        ('GET', _('Read')),
        ('POST', _('Create')),
        ('PUT', _('Update')),
        ('DELETE', _('Delete')),
        ('PATCH', _('Partial Update')),
    ]
    
    user = models.ForeignKey(get_user_model(), on_delete=models.PROTECT)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    path = models.CharField(max_length=255)
    status_code = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    
    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['-timestamp']),
            models.Index(fields=['user', '-timestamp']),
        ]
    
    def __str__(self):
        return f'{self.user} - {self.action} - {self.path} - {self.timestamp}'
