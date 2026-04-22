from django import forms
from django.utils.translation import gettext_lazy as _
from .models import Patient, Visit, Admission, Bed

DATETIME_LOCAL_FORMAT = '%Y-%m-%dT%H:%M'


class PatientChoiceField(forms.ModelChoiceField):

    def label_from_instance(self, obj):
        return f'{obj.pk} - {obj.firstname} {obj.lastname}'


class PatientForm(forms.ModelForm):

    class Meta:
        model = Patient
        fields = ['firstname', 'lastname', 'medicalhistory', 'dateofbirth']
        labels = {
            'firstname': _('First Name'),
            'lastname': _('Last Name'),
            'medicalhistory': _('Medical history'),
            'dateofbirth': _('Date of Birth'),
      
        }
        widgets = {
            'firstname': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('First name')}),
            'lastname': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('Last name')}),
            'medicalhistory': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': _('Medical history (optional)')}),
            'dateofbirth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),

        }


class VisitForm(forms.ModelForm):

    patientnumber = PatientChoiceField(
        queryset=Patient.objects.none(),
        label=_('Patient Nr.'),
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patientnumber'].queryset = Patient.objects.order_by('lastname', 'firstname', 'pk')

    class Meta:
        model = Visit
        fields = ['patientnumber', 'visitdatetime', 'duration', 'details', 'doctor', 'room']
        labels = {
            'patientnumber': _('Patient Nr.'),
            'visitdatetime': _('Visit Date & Time'),
            'duration': _('Duration (minutes)'),
            'details': _('Details'),
            'doctor': _('Doctor'),
            'room': _('Room'),
        }
        widgets = {
            'visitdatetime': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'class': 'form-control', 'type': 'datetime-local'},
            ),
            'duration': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'step': 1, 'placeholder': 'e.g. 30'}),
            'details': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'doctor': forms.Select(attrs={'class': 'form-control'}),
            'room': forms.Select(attrs={'class': 'form-control'}),
        }


class AdmissionForm(forms.ModelForm):

    patient = PatientChoiceField(
        queryset=Patient.objects.none(),
        label=_('Patient'),
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.order_by('lastname', 'firstname', 'pk')
        self.fields['bed'].queryset = Bed.objects.select_related('room').order_by('room__name', 'label')

    class Meta:
        model = Admission
        fields = ['patient', 'doctor', 'bed', 'admission_date', 'discharge_date', 'reason', 'notes']
        labels = {
            'patient': _('Patient'),
            'doctor': _('Doctor'),
            'bed': _('Bed'),
            'admission_date': _('Admission Date & Time'),
            'discharge_date': _('Discharge Date & Time'),
            'reason': _('Reason'),
            'notes': _('Notes'),
        }
        widgets = {
            'doctor': forms.Select(attrs={'class': 'form-control'}),
            'bed': forms.Select(attrs={'class': 'form-control'}),
            'admission_date': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'class': 'form-control', 'type': 'datetime-local'},
            ),
            'discharge_date': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'class': 'form-control', 'type': 'datetime-local'},
            ),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': _('Additional notes (optional)')}),
        }
