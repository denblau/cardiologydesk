from django.urls import path
from .views import (DeskPageView, PatientCreateView, VisitCreateView,
                    VisitListView, PatientListView, PatientEditView, VisitEditView)


urlpatterns = [
    path('', DeskPageView.as_view(), name='desk'), # TODO: Convert this into a welcome page , not desk
    #  TODO: Add landing page for logged in users
    
    path('patient/new/', PatientCreateView.as_view(), name='patient_new'),
    path('visit/new/', VisitCreateView.as_view(), name='visit_new'),
    path('patients/', PatientListView.as_view(), name='patient_list'),
    path('visits/', VisitListView.as_view(), name='visit_list'),
    path('patient/edit/<int:pk>/', PatientEditView.as_view(), name='patient_edit'),
    path('visit/edit/<int:pk>/', VisitEditView.as_view(), name='visit_edit')
]