from datetime import timedelta

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import (
    Admission,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Doctor,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)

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
        self.fields['room'].queryset = Room.objects.filter(room_type="examination").order_by('name')
        if not self.instance.pk and 'duration' not in self.initial:
            self.fields['duration'].initial = 30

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
        self.fields['duration'].required = False
        self.fields['discharge_date'].required = False
        if not self.instance.pk and 'duration' not in self.initial:
            self.fields['duration'].initial = 12

    class Meta:
        model = Admission
        fields = ['patient', 'doctor', 'bed', 'admission_date', 'duration', 'discharge_date', 'reason', 'notes']
        labels = {
            'patient': _('Patient'),
            'doctor': _('Doctor'),
            'bed': _('Bed'),
            'admission_date': _('Admission Date & Time'),
            'duration': _('Duration (hours)'),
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
            'duration': forms.NumberInput(
                attrs={'class': 'form-control', 'min': 1, 'step': 1, 'placeholder': 'e.g. 12'},
            ),
            'discharge_date': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'class': 'form-control', 'type': 'datetime-local'},
            ),
            'reason': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': _('Additional notes (optional)')}),
        }

    def clean(self):
        cleaned_data = super().clean()
        admission_date = cleaned_data.get('admission_date')
        discharge_date = cleaned_data.get('discharge_date')
        duration = cleaned_data.get('duration')

        if admission_date:
            if discharge_date and not duration:
                duration = max(1, round((discharge_date - admission_date).total_seconds() / 3600))
                cleaned_data['duration'] = duration
            elif duration and not discharge_date:
                discharge_date = admission_date + timedelta(hours=duration)
                cleaned_data['discharge_date'] = discharge_date
            elif not duration and not discharge_date:
                duration = 12
                discharge_date = admission_date + timedelta(hours=12)
                cleaned_data['duration'] = duration
                cleaned_data['discharge_date'] = discharge_date
            elif duration and discharge_date:
                duration = max(1, round((discharge_date - admission_date).total_seconds() / 3600))
                cleaned_data['duration'] = duration

            if discharge_date and discharge_date <= admission_date:
                self.add_error('discharge_date', _('Discharge date must be after admission date.'))

        return cleaned_data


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


class ClinicalMeasurementForm(forms.ModelForm):

    patient = PatientChoiceField(
        queryset=Patient.objects.none(),
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = ClinicalMeasurement
        fields = [
            'patient', 'measured_at',
            'systolic_bp', 'diastolic_bp', 'heart_rate', 'respiratory_rate', 'spo2', 'body_temperature',
            'weight_kg', 'height_cm',
            'total_cholesterol', 'ldl_cholesterol', 'hdl_cholesterol', 'triglycerides',
            'blood_glucose',
            'lvef', 'nt_probnp',
            'qtc_interval', 'pr_interval', 'qrs_duration',
            'notes',
        ]
        labels = {
            'measured_at': _('Measurement Date'),
            'systolic_bp': _('Systolic BP (mmHg)'),
            'diastolic_bp': _('Diastolic BP (mmHg)'),
            'heart_rate': _('Heart Rate (bpm)'),
            'respiratory_rate': _('Respiratory Rate (breaths/min)'),
            'spo2': _('SpO₂ (%)'),
            'body_temperature': _('Body Temperature (°C)'),
            'weight_kg': _('Weight (kg)'),
            'height_cm': _('Height (cm)'),
            'total_cholesterol': _('Total Cholesterol (mmol/L)'),
            'ldl_cholesterol': _('LDL Cholesterol (mmol/L)'),
            'hdl_cholesterol': _('HDL Cholesterol (mmol/L)'),
            'triglycerides': _('Triglycerides (mmol/L)'),
            'blood_glucose': _('Blood Glucose (mmol/L)'),
            'lvef': _('LVEF (%)'),
            'nt_probnp': _('NT-proBNP (pg/mL)'),
            'qtc_interval': _('QTc Interval (ms)'),
            'pr_interval': _('PR Interval (ms)'),
            'qrs_duration': _('QRS Duration (ms)'),
            'notes': _('Notes'),
        }
        widgets = {
            'measured_at': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'systolic_bp': forms.NumberInput(attrs={'class': 'form-control'}),
            'diastolic_bp': forms.NumberInput(attrs={'class': 'form-control'}),
            'heart_rate': forms.NumberInput(attrs={'class': 'form-control'}),
            'respiratory_rate': forms.NumberInput(attrs={'class': 'form-control'}),
            'spo2': forms.NumberInput(attrs={'class': 'form-control'}),
            'body_temperature': forms.NumberInput(attrs={'class': 'form-control'}),
            'weight_kg': forms.NumberInput(attrs={'class': 'form-control'}),
            'height_cm': forms.NumberInput(attrs={'class': 'form-control'}),
            'total_cholesterol': forms.NumberInput(attrs={'class': 'form-control'}),
            'ldl_cholesterol': forms.NumberInput(attrs={'class': 'form-control'}),
            'hdl_cholesterol': forms.NumberInput(attrs={'class': 'form-control'}),
            'triglycerides': forms.NumberInput(attrs={'class': 'form-control'}),
            'blood_glucose': forms.NumberInput(attrs={'class': 'form-control'}),
            'lvef': forms.NumberInput(attrs={'class': 'form-control'}),
            'nt_probnp': forms.NumberInput(attrs={'class': 'form-control'}),
            'qtc_interval': forms.NumberInput(attrs={'class': 'form-control'}),
            'pr_interval': forms.NumberInput(attrs={'class': 'form-control'}),
            'qrs_duration': forms.NumberInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.order_by('lastname', 'firstname', 'pk')
        for field_name in self.fields:
            if field_name not in ('patient', 'measured_at', 'notes'):
                self.fields[field_name].required = False

        if self.instance.pk:
            self.next_sequence = self.instance.sequence
        else:
            patient_id = self.initial.get('patient') or self.data.get('patient')
            if patient_id:
                count = ClinicalMeasurement.objects.filter(patient_id=patient_id).count()
                self.next_sequence = count + 1
            else:
                self.next_sequence = 1
