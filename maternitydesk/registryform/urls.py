from django.urls import path
from .views import (DeskPageView, PatientCreateView, VisitCreateView, BirthCreateView, NewbornCreateView,
                    VisitListView, BirthListView, NewbornListView, PatientListView)


urlpatterns = [
    path('', DeskPageView.as_view(), name='desk'),
    
    path('patient/new/', PatientCreateView.as_view(), name='patient_new'),
    path('visit/new/', VisitCreateView.as_view(), name='visit_new'),
    path('birth/new/', BirthCreateView.as_view(), name='birth_new'),
    path('newborn/new/', NewbornCreateView.as_view(), name='newborn_new'),
    path('patients/', PatientListView.as_view(), name='patient_list'),
    path('visits/', VisitListView.as_view(), name='visit_list'),
    path('births/', BirthListView.as_view(), name='birth_list'),
    path('newborns/', NewbornListView.as_view(), name='newborn_list'),
]