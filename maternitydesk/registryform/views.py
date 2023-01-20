from django.shortcuts import render

# Create your views here.

# TODO make class based views instead
# https://docs.djangoproject.com/en/4.1/ref/class-based-views/

def desk(request):
    return render(request, 'registryform/desk.html')

def list_patients(request):
    return render()

def list_patient_visits(request):
    return render()

def input_visit(request):
    return render()

def input_birth(request):
    return render()

def input_patient(request):
    return render()


