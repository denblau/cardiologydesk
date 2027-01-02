"""Registry views, one module per area (#92).

urls.py imports views from here. AuditLoggingMiddleware audits every view
defined in this package (any registryform.views.* module), so a new module
needs no registration.
"""

from .admissions import (
    AdmissionCreateView,
    AdmissionDeleteView,
    AdmissionDischargeView,
    AdmissionEditView,
    AdmissionListView,
)
from .allergies import (
    AllergyCreateView,
    AllergyDeleteView,
    AllergyEditView,
    AllergyListView,
)
from .billing import (
    BillCancelView,
    BillCreateView,
    BillDeleteView,
    BillEditView,
    BillListView,
    BillPayView,
    BillReportView,
    UnpaidBillRequiredMixin,
)
from .desk import (
    DeskView,
)
from .diagnoses import (
    DiagnosisCreateView,
    DiagnosisDeleteView,
    DiagnosisEditView,
    DiagnosisListView,
)
from .ecg import ECGReportView, ECGSummaryView
from .investigations import InvestigationListView, InvestigationUpdateView
from .measurements import (
    ClinicalMeasurementCreateView,
    ClinicalMeasurementDeleteView,
    ClinicalMeasurementEditView,
    ClinicalMeasurementListView,
)
from .medical_letters import MedicalLetterView
from .medication import (
    MedicationEntryCreateView,
    MedicationEntryDeleteView,
    MedicationEntryEditView,
    MedicationPlanView,
)
from .mixins import (
    PROTECTED_DELETE_MESSAGE,
    CreatedByMixin,
    PatientDatalistMixin,
    ProtectedDeleteMixin,
    SearchableListMixin,
)
from .pages import (
    AboutPageView,
    HomePageView,
)
from .patients import (
    PatientAdmissionsView,
    PatientArchiveView,
    PatientBillsView,
    PatientCreateView,
    PatientDetailView,
    PatientEditView,
    PatientListView,
    PatientRestoreView,
    PatientVisitsView,
)
from .recalls import RecallQueueView, RecallResolveView
from .schedule import (
    ScheduleEventsView,
    ScheduleView,
)
from .visit_notes import VisitNoteView
from .visits import (
    VisitCreateView,
    VisitDeleteView,
    VisitEditView,
    VisitListView,
    VisitStatusView,
    VisitTodayView,
)

__all__ = [
    "ECGReportView",
    "ECGSummaryView",
    "PatientDatalistMixin",
    "CreatedByMixin",
    "SearchableListMixin",
    "HomePageView",
    "DeskView",
    "InvestigationListView",
    "InvestigationUpdateView",
    "RecallQueueView",
    "RecallResolveView",
    "AboutPageView",
    "ScheduleView",
    "ScheduleEventsView",
    "PatientAdmissionsView",
    "PatientBillsView",
    "PatientCreateView",
    "PatientDetailView",
    "PatientVisitsView",
    "VisitCreateView",
    "PatientListView",
    "VisitListView",
    "VisitTodayView",
    "VisitStatusView",
    "VisitNoteView",
    "MedicalLetterView",
    "PatientEditView",
    "VisitEditView",
    "PROTECTED_DELETE_MESSAGE",
    "ProtectedDeleteMixin",
    "PatientArchiveView",
    "PatientRestoreView",
    "VisitDeleteView",
    "AdmissionCreateView",
    "AdmissionListView",
    "AdmissionEditView",
    "AdmissionDeleteView",
    "AdmissionDischargeView",
    "BillListView",
    "BillCreateView",
    "UnpaidBillRequiredMixin",
    "BillEditView",
    "BillDeleteView",
    "BillPayView",
    "BillCancelView",
    "BillReportView",
    "MedicationPlanView",
    "MedicationEntryCreateView",
    "MedicationEntryEditView",
    "MedicationEntryDeleteView",
    "ClinicalMeasurementListView",
    "AllergyCreateView",
    "AllergyDeleteView",
    "AllergyEditView",
    "AllergyListView",
    "DiagnosisCreateView",
    "DiagnosisDeleteView",
    "DiagnosisEditView",
    "DiagnosisListView",
    "ClinicalMeasurementCreateView",
    "ClinicalMeasurementEditView",
    "ClinicalMeasurementDeleteView",
]
