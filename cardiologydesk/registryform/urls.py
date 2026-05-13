from django.urls import path
from .views import (AboutPageView, AdmissionCreateView, AdmissionDeleteView, AdmissionEditView,
                    AdmissionListView, BillCreateView, BillDeleteView, BillEditView, BillListView,
                    ConsultationCodeCreateView, ConsultationCodeEditView, ConsultationCodeListView,
                    DeskView, HomePageView, PatientCreateView, PatientDeleteView, PatientEditView,
                    PatientListView, VisitCreateView, VisitDeleteView, VisitEditView, VisitListView)


urlpatterns = [
    path('', HomePageView.as_view(), name='home'),
    path('desk/', DeskView.as_view(), name='desk'),
    path('about/', AboutPageView.as_view(), name='about'),
    path('patient/new/', PatientCreateView.as_view(), name='patient_new'),
    path('visit/new/', VisitCreateView.as_view(), name='visit_new'),
    path('admission/new/', AdmissionCreateView.as_view(), name='admission_new'),
    path('patients/', PatientListView.as_view(), name='patient_list'),
    path('visits/', VisitListView.as_view(), name='visit_list'),
    path('admissions/', AdmissionListView.as_view(), name='admission_list'),
    path('bills/', BillListView.as_view(), name='bill_list'),
    path('bill/new/', BillCreateView.as_view(), name='bill_new'),
    path('bill/edit/<int:pk>/', BillEditView.as_view(), name='bill_edit'),
    path('bill/delete/<int:pk>/', BillDeleteView.as_view(), name='bill_delete'),
    path('consultation-codes/', ConsultationCodeListView.as_view(), name='consultation_code_list'),
    path('consultation-code/new/', ConsultationCodeCreateView.as_view(), name='consultation_code_new'),
    path('consultation-code/edit/<int:pk>/', ConsultationCodeEditView.as_view(), name='consultation_code_edit'),
    path('patient/edit/<int:pk>/', PatientEditView.as_view(), name='patient_edit'),
    path('visit/edit/<int:pk>/', VisitEditView.as_view(), name='visit_edit'),
    path('admission/edit/<int:pk>/', AdmissionEditView.as_view(), name='admission_edit'),
    path('patient/delete/<int:pk>/', PatientDeleteView.as_view(), name='patient_delete'),
    path('visit/delete/<int:pk>/', VisitDeleteView.as_view(), name='visit_delete'),
    path('admission/delete/<int:pk>/', AdmissionDeleteView.as_view(), name='admission_delete'),
]
