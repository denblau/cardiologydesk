"""Registry models, one module per area (#92).

Every name is re-exported here, so `from registryform.models import X` keeps
working (migration 0005 refers to registryform.models.PROTECT_FINALIZED_BILLS).
"""

from .allergies import (
    MIN_ALLERGY_MATCH_LENGTH,
    Allergy,
)
from .audit import (
    AuditLog,
)
from .billing import (
    PROTECT_FINALIZED_BILLS,
    Bill,
    ConsultationCode,
    InvoiceCounter,
)
from .clinic import ClinicProfile
from .common import (
    ADMISSION_DEFAULT_DURATION,
    VISIT_DEFAULT_DURATION,
    _format_end,
    _format_local,
    compute_admission_dates,
    created_by_field,
    local_day_range,
)
from .diagnoses import (
    Diagnosis,
    DiagnosisCode,
)
from .ecg import ECGReport
from .investigations import Investigation
from .measurements import (
    ClinicalMeasurement,
)
from .medication import (
    MedicationEntry,
    MedicationPlan,
)
from .patients import (
    Patient,
)
from .recalls import Recall
from .resources import (
    Bed,
    Doctor,
    Leave,
    Room,
    Weekday,
    WorkingHours,
    doctor_unavailable_reason,
)
from .scheduling import (
    Admission,
    Encounter,
    Visit,
)
from .visit_notes import (
    NOTE_SECTION_MAX_LENGTH,
    VisitNote,
)

__all__ = [
    "ECGReport",
    "Investigation",
    "Recall",
    "Diagnosis",
    "DiagnosisCode",
    "NOTE_SECTION_MAX_LENGTH",
    "Leave",
    "Weekday",
    "WorkingHours",
    "doctor_unavailable_reason",
    "VisitNote",
    "Allergy",
    "MIN_ALLERGY_MATCH_LENGTH",
    "created_by_field",
    "_format_end",
    "_format_local",
    "compute_admission_dates",
    "ADMISSION_DEFAULT_DURATION",
    "VISIT_DEFAULT_DURATION",
    "local_day_range",
    "Patient",
    "Doctor",
    "Room",
    "Bed",
    "Visit",
    "Admission",
    "Encounter",
    "ConsultationCode",
    "PROTECT_FINALIZED_BILLS",
    "InvoiceCounter",
    "Bill",
    "MedicationPlan",
    "MedicationEntry",
    "ClinicProfile",
    "ClinicalMeasurement",
    "AuditLog",
]
