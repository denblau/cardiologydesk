from django import forms
from django.utils.translation import gettext_lazy as _
from .models import Admission, Bed, Bill, ConsultationCode, MedicationEntry, MedicationPlan, Patient, Visit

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


class BillForm(forms.ModelForm):

    class Meta:
        model = Bill
        fields = ['patient', 'visit', 'admission', 'consultation_code', 'additional_cost']
        labels = {
            'patient': _('Patient'),
            'visit': _('Visit'),
            'admission': _('Admission'),
            'consultation_code': _('Consultation code'),
            'additional_cost': _('Additional cost'),
        }
        widgets = {
            'patient': forms.Select(attrs={'class': 'form-control'}),
            'visit': forms.Select(attrs={'class': 'form-control'}),
            'admission': forms.Select(attrs={'class': 'form-control'}),
            'consultation_code': forms.Select(attrs={'class': 'form-control'}),
            'additional_cost': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.order_by('lastname', 'firstname', 'pk')
        self.fields['visit'].queryset = Visit.objects.select_related('patientnumber').order_by('-visitdatetime')
        self.fields['admission'].queryset = Admission.objects.select_related('patient').order_by('-admission_date')
        self.fields['consultation_code'].queryset = ConsultationCode.objects.order_by('code')

    def clean(self):
        cleaned_data = super().clean()
        patient = cleaned_data.get('patient')
        visit = cleaned_data.get('visit')
        admission = cleaned_data.get('admission')

        if visit and patient and visit.patientnumber_id != patient.pk:
            self.add_error('visit', _('The selected visit must belong to the selected patient.'))

        if admission and patient and admission.patient_id != patient.pk:
            self.add_error('admission', _('The selected admission must belong to the selected patient.'))

        return cleaned_data


class MedicationEntryForm(forms.ModelForm):

    plan = forms.ModelChoiceField(
        queryset=MedicationPlan.objects.none(),
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['plan'].queryset = MedicationPlan.objects.all()

    class Meta:
        model = MedicationEntry
        fields = ['plan', 'name', 'quantity', 'frequency', 'extra_indications']
        labels = {
            'name': _('Medication Name'),
            'quantity': _('Quantity'),
            'frequency': _('Frequency'),
            'extra_indications': _('Extra Indications'),
        }
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('Medication name')}),
            'quantity': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('e.g. 10 mg')}),
            'frequency': forms.TextInput(attrs={'class': 'form-control', 'placeholder': _('e.g. twice daily')}),
            'extra_indications': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': _('Additional notes (optional)')}),
        }
