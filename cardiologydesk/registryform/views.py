
from django.views.generic import CreateView, TemplateView, ListView, UpdateView, DeleteView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from django.utils.translation import gettext_lazy as _
from .models import Patient, Visit, Admission
from django.db.models import Q
from .forms import PatientForm, VisitForm, AdmissionForm
from django.contrib.auth.mixins import LoginRequiredMixin


class PatientDatalistMixin:
    """Injects the patient queryset into template context for datalist rendering."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['patients'] = Patient.objects.order_by('lastname', 'firstname', 'pk')
        return context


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
    success_message = _('Patient saved successfully.')

class VisitCreateView(LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView):
    model = Visit
    form_class = VisitForm
    template_name = 'registryform/visit_form.html'
    success_url = '/visits'
    success_message = _('Visit saved successfully.')

class PatientListView(LoginRequiredMixin, ListView):
    model = Patient
    template_name = 'registryform/list_patients.html'
    context_object_name = 'patients'

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(Q(firstname__icontains=q) | Q(lastname__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class VisitListView(LoginRequiredMixin, ListView):
    model = Visit
    template_name = 'registryform/list_visits.html'
    context_object_name = 'visits'

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(
                Q(patientnumber__firstname__icontains=q)
                | Q(patientnumber__lastname__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context

class PatientEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Patient
    form_class = PatientForm
    template_name = 'registryform/patient_form.html'
    success_url = '/patients'
    success_message = _('Patient saved successfully.')

class VisitEditView(LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView):
    model = Visit
    form_class = VisitForm
    template_name = 'registryform/visit_form.html'
    success_url = '/visits'
    success_message = _('Visit saved successfully.')


class PatientDeleteView(LoginRequiredMixin, DeleteView):
    model = Patient
    template_name = 'registryform/confirm_delete.html'
    success_url = '/patients'

    def form_valid(self, form):
        messages.success(self.request, _('Patient deleted successfully.'))
        return super().form_valid(form)


class VisitDeleteView(LoginRequiredMixin, DeleteView):
    model = Visit
    template_name = 'registryform/confirm_delete.html'
    success_url = '/visits'

    def form_valid(self, form):
        messages.success(self.request, _('Visit deleted successfully.'))
        return super().form_valid(form)


class AdmissionCreateView(LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, CreateView):
    model = Admission
    form_class = AdmissionForm
    template_name = 'registryform/admission_form.html'
    success_url = '/admissions'
    success_message = _('Admission saved successfully.')


class AdmissionListView(LoginRequiredMixin, ListView):
    model = Admission
    template_name = 'registryform/list_admissions.html'
    context_object_name = 'admissions'

    def get_queryset(self):
        qs = super().get_queryset().select_related('patient', 'doctor', 'bed', 'bed__room')
        q = self.request.GET.get('q', '').strip()
        if q:
            qs = qs.filter(
                Q(patient__firstname__icontains=q)
                | Q(patient__lastname__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        return context


class AdmissionEditView(LoginRequiredMixin, PatientDatalistMixin, SuccessMessageMixin, UpdateView):
    model = Admission
    form_class = AdmissionForm
    template_name = 'registryform/admission_form.html'
    success_url = '/admissions'
    success_message = _('Admission saved successfully.')


class AdmissionDeleteView(LoginRequiredMixin, DeleteView):
    model = Admission
    template_name = 'registryform/confirm_delete.html'
    success_url = '/admissions'

    def form_valid(self, form):
        messages.success(self.request, _('Admission deleted successfully.'))
        return super().form_valid(form)