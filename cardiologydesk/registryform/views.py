
from django.views.generic import CreateView, TemplateView, ListView, UpdateView, DeleteView
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin
from .models import Patient, Visit, Admission
from django.db.models import Q
from .forms import PatientForm, VisitForm, AdmissionForm
from django.contrib.auth.mixins import LoginRequiredMixin
from dal import autocomplete


class PatientAutocomplete(LoginRequiredMixin, autocomplete.Select2QuerySetView):
    """Autocomplete endpoint for patient selection in the Visit form."""

    def get_queryset(self):
        qs = Patient.objects.order_by('lastname', 'firstname', 'pk')
        if self.q:
            name_filter = Q(firstname__icontains=self.q) | Q(lastname__icontains=self.q)
            try:
                pk_filter = Q(pk=int(self.q))
            except ValueError:
                pk_filter = Q()
            qs = qs.filter(name_filter | pk_filter)
        return qs

    def get_result_label(self, item):
        return f'{item.pk} - {item.firstname} {item.lastname}'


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


class AdmissionCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = Admission
    form_class = AdmissionForm
    template_name = 'registryform/admission_form.html'
    success_url = '/admissions'
    success_message = 'Admission saved successfully.'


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


class AdmissionEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Admission
    form_class = AdmissionForm
    template_name = 'registryform/admission_form.html'
    success_url = '/admissions'
    success_message = 'Admission saved successfully.'


class AdmissionDeleteView(LoginRequiredMixin, DeleteView):
    model = Admission
    template_name = 'registryform/confirm_delete.html'
    success_url = '/admissions'

    def form_valid(self, form):
        messages.success(self.request, 'Admission deleted successfully.')
        return super().form_valid(form)