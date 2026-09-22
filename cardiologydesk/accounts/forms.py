from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, PasswordResetForm, SetPasswordForm
from django.utils.translation import gettext_lazy as _

from .models import RegistrationToken

User = get_user_model()


class FormControlMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.HiddenInput):
                existing = field.widget.attrs.get("class", "")
                classes = set(existing.split()) | {"form-control"}
                field.widget.attrs["class"] = " ".join(sorted(classes))


class CustomLoginForm(FormControlMixin, AuthenticationForm):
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
            if reg_token.email.lower() != email.lower():
                raise forms.ValidationError(
                    _('The email address does not match the registration token.'),
                    code='email_mismatch',
                )
            # Attach so the view can mark it used
            self.registration_token = reg_token

        return cleaned_data


class CustomPasswordResetForm(FormControlMixin, PasswordResetForm):
    pass


class CustomSetPasswordForm(FormControlMixin, SetPasswordForm):
    pass
