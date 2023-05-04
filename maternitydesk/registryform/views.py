
from django.shortcuts import render
from django.views.generic import CreateView, TemplateView, ListView
from .models import Patient, Visit, Birth, Newborn
from .forms import PatientForm, VisitForm, BirthForm, NewbornForm

class DeskPageView(TemplateView):
    template_name = 'desk.html'

class PatientCreateView(CreateView):
    model = Patient
    form_class = PatientForm
    template_name = 'patient_form.html'
    success_url = '/'

class VisitCreateView(CreateView):
    model = Visit
    form_class = VisitForm
    template_name = 'visit_form.html'
    success_url = '/'

class BirthCreateView(CreateView):
    model = Birth
    form_class = BirthForm
    template_name = 'birth_form.html'
    success_url = '/'

class NewbornCreateView(CreateView):
    model = Newborn
    form_class = NewbornForm
    template_name = 'newborn_form.html'
    success_url = '/'

class PatientListView(ListView):
    model = Patient
    template_name = 'patient_list.html'
    context_object_name = 'patients'

class VisitListView(ListView):
    model = Visit
    template_name = 'visit_list.html'
    context_object_name = 'visits'

class BirthListView(ListView):
    model = Birth
    template_name = 'birth_list.html'
    context_object_name = 'births'

class NewbornListView(ListView):
    model = Newborn
    template_name = 'newborn_list.html'
    context_object_name = 'newborns'