"""Registry views, one module per area (#92).

urls.py imports views from here. AuditLoggingMiddleware audits every view
defined in this package (any registryform.views.* module), so a new module
needs no registration.
"""

from .admissions import (
    AdmissionCreateView,
    AdmissionDeleteView,
    AdmissionEditView,
    AdmissionListView,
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
from .measurements import (
    ClinicalMeasurementCreateView,
    ClinicalMeasurementDeleteView,
    ClinicalMeasurementEditView,
    ClinicalMeasurementListView,
)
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
    PatientArchiveView,
    PatientCreateView,
    PatientEditView,
    PatientListView,
    PatientRestoreView,
)
from .schedule import (
    ScheduleEventsView,
    ScheduleView,
)
from .visits import (
    VisitCreateView,
    VisitDeleteView,
    VisitEditView,
    VisitListView,
    VisitStatusView,
    VisitTodayView,
)

__all__ = [
    "PatientDatalistMixin",
    "CreatedByMixin",
    "SearchableListMixin",
    "HomePageView",
    "DeskView",
    "AboutPageView",
    "ScheduleView",
    "ScheduleEventsView",
    "PatientCreateView",
    "VisitCreateView",
    "PatientListView",
    "VisitListView",
    "VisitTodayView",
    "VisitStatusView",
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
    "ClinicalMeasurementCreateView",
    "ClinicalMeasurementEditView",
    "ClinicalMeasurementDeleteView",
]
