
from django.shortcuts import render
from django.views.generic import CreateView, TemplateView, ListView
from .models import Patient, Visit, Birth, Newborn
from .forms import CustomLoginForm, PatientForm, VisitForm, BirthForm, NewbornForm
from django.contrib.auth.views import LoginView, LogoutView
from .forms import CustomLoginForm, PatientForm, VisitForm, BirthForm, NewbornForm, CustomRegisterForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy


class CustomLoginView(LoginView):
    template_name = 'registryform/accounts/login.html'
    authentication_form = CustomLoginForm

class CustomLogoutView(LogoutView):
    template_name = 'registryform/accounts/logout.html'
    next_page = 'desk'

class CustomRegisterView(CreateView):
    template_name = 'registryform/accounts/register.html'
    form_class = CustomRegisterForm
    success_url = reverse_lazy('login')

class DeskPageView(TemplateView):
    template_name = 'registryform/desk.html'

class PatientCreateView(LoginRequiredMixin, CreateView):
    model = Patient
    form_class = PatientForm
    template_name = 'registryform/patient_form.html'
    success_url = '/'

class VisitCreateView(LoginRequiredMixin, CreateView):
    model = Visit
    form_class = VisitForm
    template_name = 'registryform/visit_form.html'
    success_url = '/'

class BirthCreateView(LoginRequiredMixin, CreateView):
    model = Birth
    form_class = BirthForm
    template_name = 'registryform/birth_form.html'
    success_url = '/'

class NewbornCreateView(LoginRequiredMixin, CreateView):
    model = Newborn
    form_class = NewbornForm
    template_name = 'registryform/newborn_form.html'
    success_url = '/'

class PatientListView(LoginRequiredMixin, ListView):
    model = Patient
    template_name = 'registryform/patient_list.html'
    context_object_name = 'patients'

class VisitListView(LoginRequiredMixin, ListView):
    model = Visit
    template_name = 'registryform/visit_list.html'
    context_object_name = 'visits'

class BirthListView(LoginRequiredMixin, ListView):
    model = Birth
    template_name = 'registryform/birth_list.html'
    context_object_name = 'births'

class NewbornListView(LoginRequiredMixin, ListView):
    model = Newborn
    template_name = 'registryform/newborn_list.html'
    context_object_name = 'newborns'