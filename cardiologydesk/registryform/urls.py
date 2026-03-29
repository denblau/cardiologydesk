from django.urls import path
from .views import (AboutPageView, DeskView, HomePageView, PatientCreateView, VisitCreateView,
                    VisitListView, PatientListView, PatientEditView, VisitEditView,
                    PatientDeleteView, VisitDeleteView, PatientAutocomplete)


urlpatterns = [
    path('', HomePageView.as_view(), name='home'),
    path('desk/', DeskView.as_view(), name='desk'),
    path('about/', AboutPageView.as_view(), name='about'),
    path('patient/new/', PatientCreateView.as_view(), name='patient_new'),
    path('visit/new/', VisitCreateView.as_view(), name='visit_new'),
    path('patients/', PatientListView.as_view(), name='patient_list'),
    path('visits/', VisitListView.as_view(), name='visit_list'),
    path('patient/edit/<int:pk>/', PatientEditView.as_view(), name='patient_edit'),
    path('visit/edit/<int:pk>/', VisitEditView.as_view(), name='visit_edit'),
    path('patient/delete/<int:pk>/', PatientDeleteView.as_view(), name='patient_delete'),
    path('visit/delete/<int:pk>/', VisitDeleteView.as_view(), name='visit_delete'),
    path('patient-autocomplete/', PatientAutocomplete.as_view(), name='patient_autocomplete'),
]