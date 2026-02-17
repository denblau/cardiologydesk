from django import forms
from .models import Patient, Visit


class PatientForm(forms.ModelForm):

    class Meta:
        model = Patient
        fields = ['firstname', 'lastname', 'medicalhistory', 'dateofbirth']
        labels = {
            'firstname': 'First Name',
            'lastname': 'Last Name',
            'medicalhistory': 'Medical history',
            'dateofbirth': 'Date of Birth',
      
        }
        widgets = {
            'firstname': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First name'}),
            'lastname': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last name'}),
            'medicalhistory': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Medical history (optional)'}),
            'dateofbirth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),

        }


class VisitForm(forms.ModelForm):

    class Meta:
        model = Visit
        fields = ['patientnumber', 'details']
        labels = {
            'patientnumber': 'Patient Nr.',
            'details': 'Details'
        }
        widgets = {
            'patientnumber': forms.Select(attrs={'class': 'form-control'}),
            'details': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }
