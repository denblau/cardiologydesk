from django.urls import reverse_lazy
from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import CreateView
from django.contrib import messages
from .forms import CustomLoginForm, CustomRegisterForm


class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = CustomLoginForm


class CustomLogoutView(LogoutView):
    template_name = 'accounts/logout.html'
    next_page = 'desk'


class CustomRegisterView(CreateView):
    template_name = 'accounts/register.html'
    form_class = CustomRegisterForm
    success_url = reverse_lazy('accounts:login')
    
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Registration successful! Please log in with your credentials.')
        return response
