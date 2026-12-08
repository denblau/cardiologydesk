from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, PasswordResetForm, SetPasswordForm
from django.utils.translation import gettext_lazy as _

from registryform.form_mixins import FormControlMixin

from .login_throttle import LOCKOUT_PERIOD, is_locked_out, record_failure, resolve_user
from .models import RegistrationToken

User = get_user_model()


class CustomLoginForm(FormControlMixin, AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'locked_out': _(
            'Too many failed login attempts. Try again in %(minutes)s minutes.'
        ),
    }

    def __init__(self, *args, **kwargs):
        super(CustomLoginForm, self).__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'placeholder': _('Username or email'),
            'autofocus': 'autofocus',
        })
        self.fields['password'].widget.attrs.update({
            'placeholder': _('Password'),
        })

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username and password:
            # The username field accepts a username or an email address.
            user = resolve_user(username)
            if is_locked_out(username, user):
                # Refuse without checking the password, and keep recording so
                # the lockout lasts until the guessing stops (#90).
                record_failure(self.request, username, user)
                raise forms.ValidationError(
                    self.error_messages['locked_out'],
                    code='locked_out',
                    params={'minutes': int(LOCKOUT_PERIOD.total_seconds() // 60)},
                )
            self.user_cache = authenticate(
                self.request,
                username=user.get_username() if user else username,
                password=password,
            )
            if self.user_cache is None:
                record_failure(self.request, username, user)

        if self.user_cache is None:
            username_field = getattr(self, 'username_field', None)
            field_name = username_field.verbose_name if username_field is not None else 'username'
            params = {'username': field_name}
            raise forms.ValidationError(self.error_messages['invalid_login'], code='invalid_login', params=params)

        self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data

class CustomRegisterForm(FormControlMixin, UserCreationForm):
    token = forms.UUIDField(
        label=_('Registration token'),
        help_text=_('Enter the registration token provided by an administrator.'),
        widget=forms.TextInput(attrs={
            'placeholder': _('Registration token'),
        }),
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2', 'token')
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'username' in self.fields:
            self.fields['username'].widget.attrs.update({
                'placeholder': _('Username'),
            })
        if 'email' in self.fields:
            self.fields['email'].widget.attrs.update({
                'placeholder': _('Email'),
            })
        if 'password1' in self.fields:
            self.fields['password1'].widget.attrs.update({
                'placeholder': _('Password'),
            })
        if 'password2' in self.fields:
            self.fields['password2'].widget.attrs.update({
                'placeholder': _('Confirm password'),
            })

    def clean(self):
        cleaned_data = super().clean() or {}
        token_value = cleaned_data.get('token')
        email = cleaned_data.get('email')

        if token_value and email:
            try:
                reg_token = RegistrationToken.objects.get(token=token_value)
            except RegistrationToken.DoesNotExist:
                raise forms.ValidationError(
                    _('Invalid registration token.'),
                    code='invalid_token',
                )
            if reg_token.is_used:
                raise forms.ValidationError(
                    _('This registration token has already been used.'),
                    code='token_used',
                )
            if reg_token.is_expired:
                raise forms.ValidationError(
                    _('This registration token has expired. Ask an administrator for a new one.'),
                    code='token_expired',
                )
            if reg_token.email.lower() != email.lower():
                raise forms.ValidationError(
                    _('The email address does not match the registration token.'),
                    code='email_mismatch',
                )
            # Attach so the view can claim it when creating the account.
            self.registration_token = reg_token

        return cleaned_data


class CustomPasswordResetForm(FormControlMixin, PasswordResetForm):
    pass


class CustomSetPasswordForm(FormControlMixin, SetPasswordForm):
    pass
