from django import forms
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _

from .form_mixins import FormControlMixin
from .models import (
    ADMISSION_DEFAULT_DURATION,
    VISIT_DEFAULT_DURATION,
    Admission,
    Allergy,
    Bed,
    Bill,
    ClinicalMeasurement,
    ConsultationCode,
    Diagnosis,
    DiagnosisCode,
    Doctor,
    Investigation,
    MedicationEntry,
    MedicationPlan,
    Patient,
    Room,
    Visit,
    VisitNote,
    compute_admission_dates,
)
from .validators import cnp_birth_date, validate_cnp

DATETIME_LOCAL_FORMAT = '%Y-%m-%dT%H:%M'


class InvestigationRequestForm(FormControlMixin, forms.ModelForm):
    submission_id = forms.UUIDField(widget=forms.HiddenInput)

    class Meta:
        model = Investigation
        fields = ("kind", "ordering_doctor", "reviewer")


class InvestigationPerformForm(forms.Form):
    performed_at = forms.DateTimeField(error_messages={"required": _("Enter the exam time.")})
    performer = forms.ModelChoiceField(Doctor.objects.all(), required=False)

    def clean_performed_at(self):
        performed_at = self.cleaned_data["performed_at"]
        if performed_at > timezone.now():
            raise forms.ValidationError(_("The exam time cannot be in the future."))
        return performed_at


class InvestigationReleaseForm(forms.Form):
    report_reference = forms.CharField(max_length=255, error_messages={"required": _("Enter the report reference.")})


class InvestigationCancelForm(forms.Form):
    cancellation_reason = forms.CharField(max_length=500, error_messages={"required": _("Enter a reason for cancelling.")})


class InvestigationHandoverForm(forms.Form):
    reviewer = forms.ModelChoiceField(Doctor.objects.all())


class MedicalLetterForm(FormControlMixin, forms.Form):
    issuer = forms.ModelChoiceField(
        label=_("Issuing doctor"),
        queryset=Doctor.objects.order_by("last_name", "first_name", "pk"),
    )


class PatientChoiceField(forms.ModelChoiceField):
    """The patient picker's hidden field (includes/patient_search_field.html).

    It stays empty until a suggestion is picked, so typed text alone reads as
    "required": the message says to pick from the list.
    """

    default_error_messages = {
        'required': _('Choose a patient from the suggestions.'),
        'invalid_choice': _('Choose a patient from the suggestions.'),
    }

    def label_from_instance(self, obj):
        return f'{obj.pk} - {obj.full_name}'


class PatientForm(FormControlMixin, forms.ModelForm):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['date_of_birth'].required = False

    def clean_cnp(self):
        cnp = self.cleaned_data['cnp']
        if cnp:
            validate_cnp(cnp)
        return cnp

    def clean(self):
        cleaned_data = super().clean()
        cnp = cleaned_data.get('cnp')
        if cnp:
            if not cleaned_data.get('date_of_birth'):
                cleaned_data['date_of_birth'] = cnp_birth_date(cnp)
            if not cleaned_data.get('sex'):
                if cnp[0] in '1357':
                    cleaned_data['sex'] = Patient.Sex.MALE
                elif cnp[0] in '2468':
                    cleaned_data['sex'] = Patient.Sex.FEMALE
        return cleaned_data

    class Meta:
        model = Patient
        fields = [
            'first_name', 'last_name', 'date_of_birth', 'cnp', 'sex',
            'phone', 'email', 'address', 'emergency_contact_name', 'emergency_contact_phone',
            'cnas_insured', 'insurance_house', 'private_insurer', 'medical_history',
        ]
        labels = {
            'first_name': _('First Name'),
            'last_name': _('Last Name'),
            'medical_history': _('Medical history'),
            'date_of_birth': _('Date of Birth'),

        }
        widgets = {
            'first_name': forms.TextInput(attrs={'placeholder': _('First name')}),
            'last_name': forms.TextInput(attrs={'placeholder': _('Last name')}),
            'medical_history': forms.Textarea(attrs={'rows': 4, 'placeholder': _('Medical history (optional)')}),
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'cnp': forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'off'}),
            'phone': forms.TextInput(attrs={'type': 'tel'}),
            'email': forms.EmailInput(),
            'address': forms.Textarea(attrs={'rows': 2}),
            'emergency_contact_name': forms.TextInput(),
            'insurance_house': forms.TextInput(),
            'private_insurer': forms.TextInput(),
            'emergency_contact_phone': forms.TextInput(attrs={'type': 'tel'}),
        }


class VisitForm(FormControlMixin, forms.ModelForm):
    field_suffixes = {'duration': _('min')}


    patient = PatientChoiceField(
        queryset=Patient.objects.none(),
        label=_('Patient'),
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.bookable(self.instance)
        self.fields['room'].queryset = Room.objects.examination()
        if not self.instance.pk and 'duration' not in self.initial:
            self.fields['duration'].initial = VISIT_DEFAULT_DURATION

    class Meta:
        model = Visit
        fields = ['patient', 'start_time', 'duration', 'reason', 'doctor', 'room']
        # The unit add-on already says what the duration is measured in.
        help_texts = {'duration': ''}
        labels = {
            'patient': _('Patient Nr.'),
            'start_time': _('Visit Date & Time'),
            'duration': _('Duration'),
            'reason': _('Reason for visit'),
            'doctor': _('Doctor'),
            'room': _('Room'),
        }
        widgets = {
            'start_time': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'type': 'datetime-local'},
            ),
            'duration': forms.NumberInput(attrs={'min': 1, 'step': 1, 'placeholder': _('e.g. 30')}),
            'reason': forms.Textarea(attrs={'rows': 3}),
            'doctor': forms.Select(attrs={}),
            'room': forms.Select(attrs={}),
        }


class AdmissionForm(FormControlMixin, forms.ModelForm):
    field_suffixes = {'duration': _('h')}


    patient = PatientChoiceField(
        queryset=Patient.objects.none(),
        label=_('Patient'),
        widget=forms.HiddenInput(),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.bookable(self.instance)
        self.fields['bed'].queryset = Bed.objects.select_related('room').order_by('room__name', 'label')
        self.fields['duration'].required = False
        self.fields['discharge_date'].required = False
        if not self.instance.pk and 'duration' not in self.initial:
            self.fields['duration'].initial = ADMISSION_DEFAULT_DURATION

    class Meta:
        model = Admission
        fields = ['patient', 'doctor', 'bed', 'admission_date', 'duration', 'discharge_date', 'reason', 'notes']
        # The unit add-on already says what the duration is measured in.
        help_texts = {'duration': ''}
        labels = {
            'patient': _('Patient'),
            'doctor': _('Doctor'),
            'bed': _('Bed'),
            'admission_date': _('Admission Date & Time'),
            'duration': _('Duration'),
            'discharge_date': _('Discharge Date & Time'),
            'reason': _('Reason'),
            'notes': _('Notes'),
        }
        widgets = {
            'doctor': forms.Select(attrs={}),
            'bed': forms.Select(attrs={}),
            'admission_date': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'type': 'datetime-local'},
            ),
            'duration': forms.NumberInput(
                attrs={'min': 1, 'step': 1, 'placeholder': 'e.g. 12'},
            ),
            'discharge_date': forms.DateTimeInput(
                format=DATETIME_LOCAL_FORMAT,
                attrs={'type': 'datetime-local'},
            ),
            'reason': forms.Textarea(attrs={'rows': 4}),
            'notes': forms.Textarea(attrs={'rows': 4, 'placeholder': _('Additional notes (optional)')}),
        }

    def clean(self):
        cleaned_data = super().clean() or {}
        admission_date = cleaned_data.get('admission_date')
        discharge_date = cleaned_data.get('discharge_date')
        duration = cleaned_data.get('duration')

        if admission_date:
            discharge_date, duration = compute_admission_dates(
                admission_date, discharge_date, duration
            )
            cleaned_data['duration'] = duration
            cleaned_data['discharge_date'] = discharge_date

            if discharge_date and discharge_date <= admission_date:
                self.add_error('discharge_date', _('Discharge date must be after admission date.'))

        return cleaned_data


class BillForm(FormControlMixin, forms.ModelForm):

    patient = PatientChoiceField(
        queryset=Patient.objects.none(),
        label=_('Patient'),
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = Bill
        fields = ['patient', 'visit', 'admission', 'consultation_code', 'additional_cost', 'currency']
        labels = {
            'patient': _('Patient'),
            'visit': _('Visit'),
            'admission': _('Admission'),
            'consultation_code': _('Consultation code'),
            'additional_cost': _('Additional cost'),
            'currency': _('Currency'),
        }
        widgets = {
            'visit': forms.Select(attrs={}),
            'admission': forms.Select(attrs={}),
            'consultation_code': forms.Select(attrs={}),
            'additional_cost': forms.NumberInput(attrs={'min': 0, 'step': '0.01'}),
            'currency': forms.Select(attrs={}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.by_name()
        self.fields['consultation_code'].queryset = ConsultationCode.objects.order_by('code')
        # Optional on the form so existing callers keep working; blank means RON.
        self.fields['currency'].required = False

        # List the encounters of the patient being chosen: a submitted
        # patient first, then the saved bill's, then one from the URL.
        patient_id = None
        if self.is_bound:
            try:
                patient_id = self.fields['patient'].clean(self.data.get('patient')).pk
            except forms.ValidationError:
                pass
        if not patient_id and self.instance.pk:
            patient_id = self.instance.patient_id
        if not patient_id:
            patient_id = self.initial.get('patient')

        if patient_id:
            self.fields['visit'].queryset = Visit.objects.filter(
                patient_id=patient_id
            ).select_related('patient').order_by('-start_time')
            self.fields['admission'].queryset = Admission.objects.filter(
                patient_id=patient_id
            ).select_related('patient').order_by('-admission_date')
        else:
            self.fields['visit'].queryset = Visit.objects.none()
            self.fields['admission'].queryset = Admission.objects.none()

    def clean(self):
        cleaned_data = super().clean() or {}
        patient = cleaned_data.get('patient')
        visit = cleaned_data.get('visit')
        admission = cleaned_data.get('admission')

        if visit and patient and visit.patient_id != patient.pk:
            self.add_error('visit', _('The selected visit must belong to the selected patient.'))

        if admission and patient and admission.patient_id != patient.pk:
            self.add_error('admission', _('The selected admission must belong to the selected patient.'))

        if not cleaned_data.get('currency'):
            cleaned_data['currency'] = Bill._meta.get_field('currency').default

        return cleaned_data


class BillPaymentForm(FormControlMixin, forms.ModelForm):

    class Meta:
        model = Bill
        fields = ['payment_method']
        labels = {'payment_method': _('Payment method')}
        widgets = {'payment_method': forms.Select(attrs={})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['payment_method'].required = True
        # Drop the blank "---------" choice: a payment method is mandatory.
        self.fields['payment_method'].choices = Bill.PAYMENT_METHOD_CHOICES


class BillReportForm(FormControlMixin, forms.Form):
    PERIOD_DAY = 'day'
    PERIOD_MONTH = 'month'

    period = forms.ChoiceField(
        label=_('Period'),
        choices=[(PERIOD_DAY, _('Day')), (PERIOD_MONTH, _('Month'))],
        initial=PERIOD_DAY,
    )
    date = forms.DateField(
        label=_('Date'),
        widget=forms.DateInput(attrs={'type': 'date'}),
        help_text=_('For a monthly report, any day in that month.'),
    )


class MedicationEntryForm(FormControlMixin, forms.ModelForm):

    plan = forms.ModelChoiceField(
        queryset=MedicationPlan.objects.none(),
        widget=forms.HiddenInput(),
    )
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['plan'].queryset = MedicationPlan.objects.all()
        self.allergy_matches = []
        if self.is_bound:
            # Shown only after a name matched one of the patient's allergies (#60).
            self.fields['confirm_allergy'] = forms.BooleanField(
                required=False,
                label=_('I have checked this medication against the allergy and want to save it.'),
                widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            )

    def clean(self):
        cleaned_data = super().clean()
        plan, name = cleaned_data.get('plan'), cleaned_data.get('name')
        # Re-check only a new entry or a changed name, so saving an edit
        # to the dose doesn't ask again.
        if plan and name and (not self.instance.pk or 'name' in self.changed_data):
            self.allergy_matches = [
                allergy for allergy in Allergy.for_patient(plan.patient_id)
                if allergy.matches(name)
            ]
        if self.allergy_matches and not cleaned_data.get('confirm_allergy'):
            self.add_error('name', _(
                'This medication matches the patient\'s allergy to %(allergies)s. '
                'Check it, then tick the box below to save it anyway.'
            ) % {'allergies': ', '.join(a.label for a in self.allergy_matches)})
        return cleaned_data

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
            'name': forms.TextInput(attrs={'placeholder': _('Medication name')}),
            'quantity': forms.TextInput(attrs={'placeholder': _('e.g. 10 mg')}),
            'frequency': forms.TextInput(attrs={'placeholder': _('e.g. twice daily')}),
            'extra_indications': forms.Textarea(attrs={'rows': 3, 'placeholder': _('Additional notes (optional)')}),
        }


class EncounterChoiceField(forms.ModelChoiceField):
    """A visit or admission, labelled by when it starts."""

    def __init__(self, *args, start_field, **kwargs):
        self.start_field = start_field
        super().__init__(*args, **kwargs)

    def label_from_instance(self, obj):
        start = getattr(obj, self.start_field)
        return date_format(timezone.localtime(start), 'SHORT_DATETIME_FORMAT') if start else str(obj.pk)


class DiagnosisCodeChoiceField(forms.ModelChoiceField):
    """The code picker's hidden field (includes/code_search_field.html)."""

    default_error_messages = {
        'required': _('Choose a code from the suggestions.'),
        'invalid_choice': _('Choose a code from the suggestions.'),
    }


class DiagnosisForm(FormControlMixin, forms.ModelForm):
    """A diagnosis for one patient (#61): pass ``patient``."""

    code = DiagnosisCodeChoiceField(
        queryset=DiagnosisCode.objects.none(), label=_('Diagnosis'), widget=forms.HiddenInput(),
    )
    visit = EncounterChoiceField(
        queryset=Visit.objects.none(), required=False, label=_('Visit'), start_field='start_time',
    )
    admission = EncounterChoiceField(
        queryset=Admission.objects.none(), required=False, label=_('Admission'),
        start_field='admission_date',
    )

    class Meta:
        model = Diagnosis
        fields = ['code', 'status', 'onset_date', 'visit', 'admission', 'notes']
        widgets = {
            'onset_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, patient, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.patient = patient
        # Codes offered in the picker, plus the one already chosen even if
        # it has since been retired in the admin.
        codes = DiagnosisCode.objects.filter(is_active=True)
        if self.instance.code_id:
            codes = codes | DiagnosisCode.objects.filter(pk=self.instance.code_id)
        self.fields['code'].queryset = codes.order_by('code')
        self.fields['visit'].queryset = patient.visit_set.order_by('-start_time')
        self.fields['admission'].queryset = patient.admission_set.order_by('-admission_date')


class VisitNoteForm(FormControlMixin, forms.ModelForm):
    """Consultation notes for one visit (#62).

    ``reason`` lives on the visit (it is written when booking), so it is a
    plain form field here and :meth:`save` writes it back to the visit.
    """

    reason = forms.CharField(
        label=_('Reason for visit'),
        required=False,
        max_length=1000,
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = VisitNote
        fields = [
            'history_of_present_illness', 'physical_examination', 'ecg_interpretation',
            'assessment', 'plan', 'follow_up_date',
        ]
        widgets = {
            'history_of_present_illness': forms.Textarea(attrs={'rows': 4}),
            'physical_examination': forms.Textarea(attrs={'rows': 4}),
            'ecg_interpretation': forms.Textarea(attrs={'rows': 3}),
            'assessment': forms.Textarea(attrs={'rows': 3}),
            'plan': forms.Textarea(attrs={'rows': 4}),
            'follow_up_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'reason' not in self.initial:
            self.initial['reason'] = self.instance.visit.reason or ''

    def save(self, commit=True):
        note = super().save(commit=commit)
        visit = note.visit
        reason = self.cleaned_data['reason'] or None
        if commit and reason != (visit.reason or None):
            visit.reason = reason
            visit.save(update_fields=["reason"])
        return note


class VisitVitalsForm(FormControlMixin, forms.ModelForm):
    """The usual vitals for a visit, saved as a ClinicalMeasurement (#62)."""

    prefix = 'vitals'
    field_suffixes = {
        'systolic_bp': 'mmHg',
        'diastolic_bp': 'mmHg',
        'heart_rate': _('bpm'),
        'spo2': '%',
        'weight_kg': 'kg',
    }

    class Meta:
        model = ClinicalMeasurement
        fields = ['systolic_bp', 'diastolic_bp', 'heart_rate', 'spo2', 'weight_kg']
        labels = {
            'systolic_bp': _('Systolic BP'),
            'diastolic_bp': _('Diastolic BP'),
            'heart_rate': _('Heart Rate'),
            'spo2': _('SpO₂'),
            'weight_kg': _('Weight'),
        }

    @property
    def has_values(self):
        return any(
            self.cleaned_data.get(name) is not None for name in self._meta.fields
        )


class AllergyForm(FormControlMixin, forms.ModelForm):

    class Meta:
        model = Allergy
        fields = ['substance', 'severity', 'reaction', 'recorded_on']
        widgets = {
            'substance': forms.TextInput(attrs={'placeholder': _('e.g. Penicillin')}),
            'reaction': forms.TextInput(attrs={'placeholder': _('e.g. rash, anaphylaxis (optional)')}),
            'recorded_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }


class ClinicalMeasurementForm(FormControlMixin, forms.ModelForm):
    # Units shown as input-group add-ons by includes/form_field.html.
    field_suffixes = {
        'systolic_bp': 'mmHg',
        'diastolic_bp': 'mmHg',
        'heart_rate': _('bpm'),
        'respiratory_rate': _('breaths/min'),
        'spo2': '%',
        'body_temperature': '°C',
        'weight_kg': 'kg',
        'height_cm': 'cm',
        'total_cholesterol': 'mmol/L',
        'ldl_cholesterol': 'mmol/L',
        'hdl_cholesterol': 'mmol/L',
        'triglycerides': 'mmol/L',
        'blood_glucose': 'mmol/L',
        'lvef': '%',
        'nt_probnp': 'pg/mL',
        'qtc_interval': 'ms',
        'pr_interval': 'ms',
        'qrs_duration': 'ms',
    }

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
            'systolic_bp': _('Systolic BP'),
            'diastolic_bp': _('Diastolic BP'),
            'heart_rate': _('Heart Rate'),
            'respiratory_rate': _('Respiratory Rate'),
            'spo2': _('SpO₂'),
            'body_temperature': _('Body Temperature'),
            'weight_kg': _('Weight'),
            'height_cm': _('Height'),
            'total_cholesterol': _('Total Cholesterol'),
            'ldl_cholesterol': _('LDL Cholesterol'),
            'hdl_cholesterol': _('HDL Cholesterol'),
            'triglycerides': _('Triglycerides'),
            'blood_glucose': _('Blood Glucose'),
            'lvef': _('LVEF'),
            'nt_probnp': _('NT-proBNP'),
            'qtc_interval': _('QTc Interval'),
            'pr_interval': _('PR Interval'),
            'qrs_duration': _('QRS Duration'),
            'notes': _('Notes'),
        }
        widgets = {
            'measured_at': forms.DateInput(attrs={'type': 'date'}),
            'systolic_bp': forms.NumberInput(attrs={}),
            'diastolic_bp': forms.NumberInput(attrs={}),
            'heart_rate': forms.NumberInput(attrs={}),
            'respiratory_rate': forms.NumberInput(attrs={}),
            'spo2': forms.NumberInput(attrs={}),
            'body_temperature': forms.NumberInput(attrs={}),
            'weight_kg': forms.NumberInput(attrs={}),
            'height_cm': forms.NumberInput(attrs={}),
            'total_cholesterol': forms.NumberInput(attrs={}),
            'ldl_cholesterol': forms.NumberInput(attrs={}),
            'hdl_cholesterol': forms.NumberInput(attrs={}),
            'triglycerides': forms.NumberInput(attrs={}),
            'blood_glucose': forms.NumberInput(attrs={}),
            'lvef': forms.NumberInput(attrs={}),
            'nt_probnp': forms.NumberInput(attrs={}),
            'qtc_interval': forms.NumberInput(attrs={}),
            'pr_interval': forms.NumberInput(attrs={}),
            'qrs_duration': forms.NumberInput(attrs={}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = Patient.objects.by_name()
        for field_name in self.fields:
            if field_name not in ('patient', 'measured_at', 'notes'):
                self.fields[field_name].required = False

        if self.instance.pk:
            self.next_sequence = self.instance.sequence
        else:
            patient_id = self.initial.get('patient') or self.data.get('patient')
            if patient_id:
                self.next_sequence = ClinicalMeasurement.next_sequence_for(patient_id)
            else:
                self.next_sequence = 1
