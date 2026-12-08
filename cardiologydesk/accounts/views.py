from typing import cast

from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView
from django.db import transaction
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView

from .forms import CustomLoginForm, CustomRegisterForm
from .models import RegistrationToken


class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = CustomLoginForm


class CustomLogoutView(LogoutView):
    # POST only (Django's LogoutView refuses GET with 405), so a link or an
    # image on another page cannot log a user out (#90). The site menu's
    # logout button is a form with {% csrf_token %}.
    template_name = 'accounts/logout.html'
    next_page = cast(str, reverse_lazy('home'))

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, _('You have been logged out successfully.'))
        return response


class CustomRegisterView(CreateView):
    template_name = 'accounts/register.html'
    form_class = CustomRegisterForm
    success_url = reverse_lazy('accounts:login')
    
    def form_valid(self, form):
        reg_token = form.registration_token
        with transaction.atomic():
            # Claim the token with a conditional update, so of two
            # simultaneous registrations only one can use it. Creating the
            # account in the same transaction means a failure leaves the
            # token unused (#90).
            claimed = RegistrationToken.objects.filter(
                pk=reg_token.pk,
                is_used=False,
                created_at__gt=RegistrationToken.valid_since(),
            ).update(is_used=True)
            if not claimed:
                form.add_error('token', _('This registration token is no longer valid.'))
                return self.form_invalid(form)
            response = super().form_valid(form)
        messages.success(self.request, _('Registration successful! Please log in with your credentials.'))
        return response

