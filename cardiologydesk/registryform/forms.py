from django import forms
from dal import autocomplete
from .models import Patient, Visit, Admission, Bed


class PatientChoiceField(forms.ModelChoiceField):

    def label_from_instance(self, obj):
        return f'{obj.pk} - {obj.firstname} {obj.lastname}'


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

    patientnumber = PatientChoiceField(
        queryset=Patient.objects.none(),
        label='Patient Nr.',
        widget=autocomplete.ModelSelect2(
            url='patient_autocomplete',
            attrs={'class': 'form-control', 'data-placeholder': 'Type a name or patient number…'},
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patientnumber'].queryset = Patient.objects.order_by('lastname', 'firstname', 'pk')

    class Meta:
        model = Visit
        fields = ['patientnumber', 'visitdatetime', 'duration', 'details', 'doctor', 'room']
        labels = {
            'patientnumber': 'Patient Nr.',
            'visitdatetime': 'Visit Date & Time',
            'duration': 'Duration (minutes)',
            'details': 'Details',
            'doctor': 'Doctor',
            'room': 'Room',
        }
        widgets = {
            'visitdatetime': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'duration': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'step': 1, 'placeholder': 'e.g. 30'}),
            'details': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'doctor': forms.Select(attrs={'class': 'form-control'}),
            'room': forms.Select(attrs={'class': 'form-control'}),
        }


class AdmissionForm(forms.ModelForm):

    patient = PatientChoiceField(
        queryset=Patient.objects.none(),
        label='Patient',
        widget=autocomplete.ModelSelect2(
            url='patient_autocomplete',
            attrs={'class': 'form-control', 'data-placeholder': 'Type a name or patient number…'},
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.order_by('lastname', 'firstname', 'pk')
        self.fields['bed'].queryset = Bed.objects.select_related('room').order_by('room__number', 'label')

    class Meta:
        model = Admission
        fields = ['patient', 'doctor', 'bed', 'admission_date', 'discharge_date', 'reason', 'notes']
        labels = {
            'patient': 'Patient',
            'doctor': 'Doctor',
            'bed': 'Bed',
            'admission_date': 'Admission Date & Time',
            'discharge_date': 'Discharge Date & Time',
            'reason': 'Reason',
            'notes': 'Notes',
        }
        widgets = {
            'doctor': forms.Select(attrs={'class': 'form-control'}),
            'bed': forms.Select(attrs={'class': 'form-control'}),
            'admission_date': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'discharge_date': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Additional notes (optional)'}),
        }
