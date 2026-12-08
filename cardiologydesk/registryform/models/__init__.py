"""Registry models, one module per area (#92).

Every name is re-exported here, so `from registryform.models import X` keeps
working (migration 0005 refers to registryform.models.PROTECT_FINALIZED_BILLS).
"""

from .audit import (
    AuditLog,
)
from .billing import (
    PROTECT_FINALIZED_BILLS,
    Bill,
    ConsultationCode,
    InvoiceCounter,
)
from .common import (
    _compute_admission_dates,
    _ensure_datetime,
    _format_local,
    created_by_field,
)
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
from .resources import (
    Bed,
    Doctor,
    Room,
)
from .scheduling import (
    Admission,
    Encounter,
    Visit,
)

__all__ = [
    "created_by_field",
    "_ensure_datetime",
    "_format_local",
    "_compute_admission_dates",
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
    "ClinicalMeasurement",
    "AuditLog",
]
