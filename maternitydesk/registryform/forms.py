from django import forms
from django.forms import widgets

from .models import Newborn, Patient, Birth

class PatientForm(forms.ModelForm):

    class Meta:
        model = Patient
        fields = ['firstname','lastname','dateofbirth','age']
        labels = {
            'firstname':'First Name',
            'lastname':'Last Name',
            'dateOfBirth':'Date of Birth',
            'age':'Age'
        }

class BirthForm(forms.ModelForm):

    class Meta:
        model = Birth
        fields = ['patientnumber', 'internment_datetime', 'birth_datetime', 'extra_info']
        labels = {
            'patientnumber' : 'Patient Nr.',
            'internment_datetime' : 'Date and Time of Internment',
            'birth_datetime' : 'Date and Time of Birth',
            'extra_info' : 'Extra Information'
        }

class NewbornForm(forms.ModelForm):

    class Meta:
        model = Newborn
        fields = ['birthnumber', 'apgar_score', 'weight', 'extra_info']
        labels = {
            'birthnumber': 'Birth Nr.',
            'apgar_score' : 'APGAR Score',
            'weight' : 'Weight(kg)',
            'extra_info' : 'Extra Information'
        }