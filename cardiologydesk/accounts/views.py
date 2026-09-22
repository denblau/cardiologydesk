from typing import cast
from django.urls import reverse_lazy
from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import CreateView
from django.contrib import messages
from django.utils.translation import gettext_lazy as _
from .forms import CustomLoginForm, CustomRegisterForm


class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = CustomLoginForm


class CustomLogoutView(LogoutView):
    template_name = 'accounts/logout.html'
    next_page = cast(str, reverse_lazy('home'))
    
    def get(self, request, *args, **kwargs):
        return self.post(request, *args, **kwargs)
    
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.success(request, _('You have been logged out successfully.'))
        return response


class CustomRegisterView(CreateView):
    template_name = 'accounts/register.html'
    form_class = CustomRegisterForm
    success_url = reverse_lazy('accounts:login')
    
    def form_valid(self, form):
        response = super().form_valid(form)
        # Mark the registration token as used
        reg_token = getattr(form, 'registration_token', None)
        if reg_token is not None:
            reg_token.is_used = True
            reg_token.save(update_fields=['is_used'])
        messages.success(self.request, _('Registration successful! Please log in with your credentials.'))
        return response

