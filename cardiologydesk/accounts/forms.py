from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, PasswordResetForm, SetPasswordForm
from django.utils.translation import gettext_lazy as _

User = get_user_model()

class CustomLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super(CustomLoginForm, self).__init__(*args, **kwargs)
        # Add Bootstrap classes and placeholders
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': _('Username or email'),
            'autofocus': 'autofocus',
            'id': 'id_username',
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': _('Password'),
            'id': 'id_password',
        })

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username and password:
            # First try regular authentication (username)
            self.user_cache = authenticate(self.request, username=username, password=password)

            # If that failed and the input looks like an email, try to resolve by email
            if self.user_cache is None and '@' in username:
                User = get_user_model()
                try:
                    user = User.objects.get(email__iexact=username)
                except User.DoesNotExist:
                    user = None
                if user:
                    self.user_cache = authenticate(self.request, username=user.get_username(), password=password)

        if self.user_cache is None:
            params = {'username': getattr(self, 'username_field', None).verbose_name if getattr(self, 'username_field', None) is not None else 'username'}
            raise forms.ValidationError(self.error_messages['invalid_login'], code='invalid_login', params=params)

        self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data

class CustomRegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2')
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Add Bootstrap classes and placeholders
        if 'username' in self.fields:
            self.fields['username'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': _('Username'),
                'id': 'id_username',
            })
        if 'email' in self.fields:
            self.fields['email'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': _('Email'),
                'id': 'id_email',
            })
        if 'password1' in self.fields:
            self.fields['password1'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': _('Password'),
                'id': 'id_password1',
            })
        if 'password2' in self.fields:
            self.fields['password2'].widget.attrs.update({
                'class': 'form-control',
                'placeholder': _('Confirm password'),
                'id': 'id_password2',
            })


class CustomPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({'class': 'form-control'})


class CustomSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].widget.attrs.update({'class': 'form-control'})
        self.fields['new_password2'].widget.attrs.update({'class': 'form-control'})
