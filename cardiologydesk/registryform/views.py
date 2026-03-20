
from django.views.generic import CreateView, TemplateView, ListView, UpdateView, DeleteView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from .models import Patient, Visit
from .forms import PatientForm, VisitForm
from django.contrib.auth.mixins import LoginRequiredMixin

class HomePageView(TemplateView):
    template_name = 'registryform/home.html'

class DeskView(TemplateView):
    template_name = 'registryform/desk.html'

class AboutPageView(TemplateView):
    template_name = 'registryform/about.html'

class PatientCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Patient
    form_class = PatientForm
    template_name = 'registryform/patient_form.html'
    success_url = '/patients'
    success_message = 'Patient saved successfully.'

class VisitCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Visit
    form_class = VisitForm
    template_name = 'registryform/visit_form.html'
    success_url = '/visits'
    success_message = 'Visit saved successfully.'

class PatientListView(LoginRequiredMixin, ListView):
    model = Patient
    template_name = 'registryform/list_patients.html'
    context_object_name = 'patients'

class VisitListView(LoginRequiredMixin, ListView):
    model = Visit
    template_name = 'registryform/list_visits.html'
    context_object_name = 'visits'

class PatientEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = 'registryform/patient_form.html'
    success_url = '/patients'
    success_message = 'Patient saved successfully.'

class VisitEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Visit
    form_class = VisitForm
    template_name = 'registryform/visit_form.html'
    success_url = '/visits'
    success_message = 'Visit saved successfully.'


class PatientDeleteView(LoginRequiredMixin, DeleteView):
    model = Patient
    template_name = 'registryform/confirm_delete.html'
    success_url = '/patients'

    def form_valid(self, form):
        messages.success(self.request, 'Patient deleted successfully.')
        return super().form_valid(form)


class VisitDeleteView(LoginRequiredMixin, DeleteView):
    model = Visit
    template_name = 'registryform/confirm_delete.html'
    success_url = '/visits'

    def form_valid(self, form):
        messages.success(self.request, 'Visit deleted successfully.')
        return super().form_valid(form)