from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.forms import UserCreationForm

from .models import Newborn, Patient, Birth, Visit

class CustomLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super(CustomLoginForm, self).__init__(*args, **kwargs)
        # Add Bootstrap classes and placeholders
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Username or email',
            'autofocus': 'autofocus',
            'id': 'id_username',
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Password',
            'id': 'id_password',
        })


class CustomRegisterForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Add Bootstrap classes and placeholders
        if 'username' in self.fields:
            self.fields['username'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': 'Username',
                'id': 'id_username',
            })
        if 'password1' in self.fields:
            self.fields['password1'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': 'Password',
                'id': 'id_password1',
            })
        if 'password2' in self.fields:
            self.fields['password2'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': 'Confirm password',
                'id': 'id_password2',
            })

        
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


class BirthForm(forms.ModelForm):

    class Meta:
        model = Birth
        fields = ['patientnumber', 'internment_datetime',
                  'birth_datetime', 'extra_info']
        labels = {
            'patientnumber': 'Patient Nr.',
            'internment_datetime': 'Date and Time of Internment',
            'birth_datetime': 'Date and Time of Birth',
            'extra_info': 'Extra Information'
        }


class NewbornForm(forms.ModelForm):

    class Meta:
        model = Newborn
        fields = ['birthnumber', 'apgar_score', 'weight', 'gender','extra_info']
        labels = {
            'birthnumber': 'Birth Nr.',
            'apgar_score': 'APGAR Score',
            'weight': 'Weight(kg)',
            'gender': 'Gender',
            'extra_info': 'Extra Information'
        }


class VisitForm(forms.ModelForm):
    # TODO: this should be connected with Birth/Newborn at a certain point in the timeline

    class Meta:
        model = Visit
        fields = ['patientnumber', 'details']
        labels = {
            'patientnumber': 'Patient Nr.',
            'details': 'Details'
        }
