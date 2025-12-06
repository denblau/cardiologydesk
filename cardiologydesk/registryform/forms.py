from django import forms

from .models import Patient, Visit

class PatientForm(forms.ModelForm):

    class Meta:
        model = Patient
        fields = ['firstname', 'lastname', 'dateofbirth', 'age']
        labels = {
            'firstname': 'First Name',
            'lastname': 'Last Name',
            'dateOfBirth': 'Date of Birth',
            'age': 'Age'
        }


class VisitForm(forms.ModelForm):

    class Meta:
        model = Visit
        fields = ['patientnumber', 'details']
        labels = {
            'patientnumber': 'Patient Nr.',
            'details': 'Details'
        }
