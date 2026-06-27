# Cardiology Desk – Model Schema

This diagram is generated from the Django models in `cardiologydesk/registryform/models.py` and `cardiologydesk/accounts/models.py`.
Update this file whenever the model definitions change.

```mermaid
erDiagram

    %% ── accounts app ──────────────────────────────────────────────

    CustomUser {
        int id PK
        string username
        string email
        string password
        string first_name
        string last_name
        bool is_active
        bool is_staff
        bool is_superuser
        datetime date_joined
        datetime last_login
    }

    RegistrationToken {
        int id PK
        string email
        uuid token
        bool is_used
        datetime created_at
        int created_by_id FK
    }

    %% ── registryform app ──────────────────────────────────────────

    Patient {
        int id PK
        string firstname
        string lastname
        encrypted medicalhistory
        encrypted dateofbirth
        datetime registration_date
    }

    Doctor {
        int id PK
        string firstname
        string lastname
        string specialization "General | Cardiologist"
    }

    Room {
        int id PK
        string name
        string location
        string room_type "examination | ward"
    }

    Bed {
        int id PK
        string label
        int room_id FK "ward rooms only"
    }

    Visit {
        int id PK
        int patientnumber_id FK
        encrypted details
        date creationdate
        datetime visitdatetime
        int duration "minutes"
        int doctor_id FK
        int room_id FK
    }

    Admission {
        int id PK
        int patient_id FK
        int doctor_id FK
        int bed_id FK
        datetime admission_date
        datetime discharge_date
        encrypted reason
        encrypted notes
    }

    ConsultationCode {
        int id PK
        string code
        string description
        decimal fixed_cost
    }

    Bill {
        int id PK
        int patient_id FK
        int visit_id FK "XOR admission_id"
        int admission_id FK "XOR visit_id"
        int consultation_code_id FK
        decimal additional_cost
        datetime created_at
    }

    AuditLog {
        int id PK
        int user_id FK
        string action "GET|POST|PUT|PATCH|DELETE"
        string path
        int status_code
        datetime timestamp
    }

    MedicationPlan {
        int id PK
        int patient_id FK "one-to-one"
        datetime created_at
    }

    MedicationEntry {
        int id PK
        int plan_id FK
        encrypted name
        encrypted quantity
        encrypted frequency
        encrypted extra_indications
    }

    ClinicalMeasurement {
        int id PK
        int patient_id FK
        date measured_at
        int sequence
        int systolic_bp "mmHg"
        int diastolic_bp "mmHg"
        int heart_rate "bpm"
        int respiratory_rate "breaths/min"
        decimal spo2 "%"
        decimal body_temperature "°C"
        decimal weight_kg "kg"
        decimal height_cm "cm"
        decimal total_cholesterol "mmol/L"
        decimal ldl_cholesterol "mmol/L"
        decimal hdl_cholesterol "mmol/L"
        decimal triglycerides "mmol/L"
        decimal blood_glucose "mmol/L"
        decimal lvef "%"
        decimal nt_probnp "pg/mL"
        int qtc_interval "ms"
        int pr_interval "ms"
        int qrs_duration "ms"
        text notes
    }

    %% ── relationships ─────────────────────────────────────────────

    CustomUser ||--o{ RegistrationToken : "created_by"

    Room      ||--o{ Bed              : "beds"
    Patient   ||--o{ Visit            : "patientnumber"
    Doctor    |o--o{ Visit            : "doctor"
    Room      |o--o{ Visit            : "room"
    Patient   ||--o{ Admission        : "patient"
    Doctor    |o--o{ Admission        : "doctor"
    Bed       |o--o{ Admission        : "bed"
    Patient   ||--o{ Bill             : "bills"
    Visit     |o--o{ Bill             : "bills"
    Admission |o--o{ Bill             : "bills"
    ConsultationCode ||--o{ Bill      : "bills"
    CustomUser ||--o{ AuditLog        : "user"
    Patient   ||--o| MedicationPlan   : "medication_plan"
    MedicationPlan ||--o{ MedicationEntry : "entries"
    Patient ||--o{ ClinicalMeasurement : "measurements"
```

## Notes

- Fields marked **`encrypted`** use `django-encrypted-model-fields` and are stored ciphertext-only in the database (`Patient.medicalhistory`, `Patient.dateofbirth`, `Visit.details`, `Admission.reason`, `Admission.notes`, `MedicationEntry.name`, `MedicationEntry.quantity`, `MedicationEntry.frequency`, `MedicationEntry.extra_indications`).
- `Bill` has a database-level `CheckConstraint` (`bill_requires_single_encounter`) that enforces exactly one of `visit` or `admission` to be set (the XOR relationship shown above).
- `Bed.room` is limited to rooms with `room_type = 'ward'` via `limit_choices_to`.
- `MedicationPlan` is a one-to-one extension of `Patient` — created on demand, at most one per patient.
- `ClinicalMeasurement` stores key cardiology-relevant clinical and biometric parameters per patient. All measurement value fields are optional (nullable) except `patient` and `measured_at`. `sequence` is auto-assigned per patient on first save.
- All core domain models carry `HistoricalRecords()` from `django-simple-history` for full change history.
- `AuditLog` is immutable — no update or delete operations are permitted through any interface.
