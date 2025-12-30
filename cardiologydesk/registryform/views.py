
from django.views.generic import CreateView, TemplateView, ListView, UpdateView
from .models import Patient, Visit
from .forms import PatientForm, VisitForm
from django.contrib.auth.mixins import LoginRequiredMixin

class DeskPageView(TemplateView):
    template_name = 'registryform/home.html'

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

class PatientListView(LoginRequiredMixin, ListView):
    model = Patient
    template_name = 'registryform/patient_list.html'
    context_object_name = 'patients'

class VisitListView(LoginRequiredMixin, ListView):
    model = Visit
    template_name = 'registryform/visit_list.html'
    context_object_name = 'visits'

class PatientEditView(LoginRequiredMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = 'registryform/patient_form.html'
    success_url = '/patients'

class VisitEditView(LoginRequiredMixin, UpdateView):
    model = Visit
    form_class = VisitForm
    template_name = 'registryform/visit_form.html'
    success_url = '/visits'