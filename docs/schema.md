# Cardiology Desk – Model Schema

This diagram is generated from the Django models in `cardiologydesk/registryform/models/` and `cardiologydesk/accounts/models.py`.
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
        datetime created_at "expires 7 days later (computed, not stored)"
        int created_by_id FK
    }

    FailedLoginAttempt {
        int id PK
        string username "as entered, username or email"
        int user_id FK "nullable, CustomUser"
        string ip_address "nullable"
        datetime timestamp
    }

    %% ── registryform app ──────────────────────────────────────────

    Patient {
        int id PK
        string first_name
        string last_name
        encrypted medical_history
        encrypted date_of_birth
        encrypted cnp
        string sex "male | female | blank"
        encrypted phone
        encrypted email
        encrypted address
        encrypted emergency_contact_name
        encrypted emergency_contact_phone
        bool cnas_insured "nullable, unknown when unset"
        encrypted insurance_house
        encrypted private_insurer
        datetime registration_date
        bool is_archived "default false; archived patients can't be booked"
        datetime archived_at "nullable"
        int archived_by_id FK "nullable, CustomUser"
    }

    ClinicProfile {
        int id PK "at most one row"
        string display_name
        string legal_name
        string tax_id
        text registered_address
        text practice_address
        string phone
        string email
    }

    Doctor {
        int id PK
        string first_name
        string last_name
        string specialization "General | Cardiologist"
        string professional_title "optional title or grade"
        string stamp_code "optional cod de parafă, preserves leading zeros"
        int user_id FK "nullable, one-to-one CustomUser"
    }

    WorkingHours {
        int id PK
        int doctor_id FK
        int weekday "0 = Monday … 6 = Sunday"
        time start
        time end "after start"
    }

    Leave {
        int id PK
        int doctor_id FK
        date start_date
        date end_date "not before start_date"
        string reason "blank allowed"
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
        int patient_id FK
        encrypted reason "nullable, reason for visit"
        date created_at
        datetime start_time
        int duration "minutes, default 30"
        int doctor_id FK
        int room_id FK "examination rooms only"
        int recall_id FK "nullable, SET_NULL"
        string status "scheduled | checked_in | in_progress | completed | cancelled | no_show"
        int created_by_id FK "nullable, CustomUser"
    }

    Admission {
        int id PK
        int patient_id FK
        int doctor_id FK
        int bed_id FK "ward rooms only"
        datetime admission_date
        int duration "hours, default 12"
        datetime discharge_date
        encrypted reason
        encrypted notes
        int created_by_id FK "nullable, CustomUser"
    }

    Encounter {
        int id PK
        int room_id FK
        int bed_id FK "nullable, ward admissions only"
        int patient_id FK
        int doctor_id FK "nullable"
        datetime start_time
        datetime end_time
        string encounter_type "visit | admission"
        int visit_id FK "one-to-one, XOR admission_id"
        int admission_id FK "one-to-one, XOR visit_id"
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
        string currency "RON | EUR, default RON"
        datetime created_at
        int invoice_number "unique, sequential, never reused"
        string status "unpaid | paid | cancelled"
        datetime paid_at "nullable"
        string payment_method "cash | card | transfer | insurance, blank until paid"
        int created_by_id FK "nullable, CustomUser"
    }

    InvoiceCounter {
        int id PK
        string name "unique, e.g. invoice"
        int last_value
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

    Allergy {
        int id PK
        int patient_id FK
        encrypted substance
        encrypted reaction "nullable"
        string severity "severe | moderate | mild"
        date recorded_on
        int created_by_id FK "nullable, CustomUser"
    }

    DiagnosisCode {
        int id PK
        string code UK "ICD-10, e.g. I48.0"
        string name_en
        string name_ro "blank falls back to name_en"
        bool is_active "offered in the picker"
    }

    Diagnosis {
        int id PK
        int patient_id FK
        int code_id FK "PROTECT"
        string status "active | resolved"
        date onset_date "nullable"
        int visit_id FK "nullable, SET_NULL"
        int admission_id FK "nullable, SET_NULL"
        encrypted notes "nullable"
        datetime recorded_at
        int created_by_id FK "nullable, CustomUser"
    }

    VisitNote {
        int id PK
        int visit_id FK "one-to-one, CASCADE"
        encrypted history_of_present_illness "nullable"
        encrypted physical_examination "nullable"
        encrypted ecg_interpretation "nullable"
        encrypted assessment "nullable"
        encrypted plan "nullable"
        date follow_up_date "nullable"
        datetime updated_at
    }

    Recall {
        int id PK
        int note_id FK
        date due_on
        string state "open | completed | declined | superseded"
        int created_by_id FK "nullable, CustomUser"
        datetime resolved_at "nullable"
        int resolved_by_id FK "nullable, CustomUser"
        bool completed_by_visit "set by the booking's status, which may then undo it"
    }

    ClinicalMeasurement {
        int id PK
        int patient_id FK
        int visit_id FK "nullable, SET_NULL"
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
        encrypted notes
        int created_by_id FK "nullable, CustomUser"
    }

    %% ── relationships ─────────────────────────────────────────────

    CustomUser ||--o{ RegistrationToken : "created_by"
    CustomUser |o--o{ FailedLoginAttempt : "failed_login_attempts"
    CustomUser |o--o| Doctor          : "doctor_profile"
    CustomUser |o--o{ Patient         : "archived_by"
    CustomUser |o--o{ Visit           : "created_by"
    CustomUser |o--o{ Admission       : "created_by"
    CustomUser |o--o{ Bill            : "created_by"
    CustomUser |o--o{ ClinicalMeasurement : "created_by"
    CustomUser |o--o{ Allergy : "created_by"
    CustomUser |o--o{ Diagnosis : "created_by"

    Room      ||--o{ Bed              : "beds"
    Room      ||--o{ Encounter        : "encounters"
    Bed       |o--o{ Encounter        : "encounters"
    Patient   ||--o{ Encounter        : "encounters"
    Doctor    |o--o{ Encounter        : "encounters"
    Visit     ||--o| Encounter        : "encounter"
    Admission ||--o| Encounter        : "encounter"
    Patient   ||--o{ Visit            : "patient"
    Doctor    |o--o{ Visit            : "doctor"
    Room      ||--o{ Visit            : "room"
    Patient   ||--o{ Admission        : "patient"
    Doctor    |o--o{ Admission        : "doctor"
    Bed       ||--o{ Admission        : "bed"
    Patient   ||--o{ Bill             : "bills"
    Visit     |o--o{ Bill             : "bills (protects paid/cancelled)"
    Admission |o--o{ Bill             : "bills (protects paid/cancelled)"
    ConsultationCode ||--o{ Bill      : "bills"
    CustomUser ||--o{ AuditLog        : "user"
    Patient   ||--o| MedicationPlan   : "medication_plan"
    MedicationPlan ||--o{ MedicationEntry : "entries"
    Patient ||--o{ ClinicalMeasurement : "measurements"
    Patient ||--o{ Allergy : "allergies"
    Patient ||--o{ Diagnosis : "diagnoses"
    DiagnosisCode ||--o{ Diagnosis : "diagnoses"
    Visit |o--o{ Diagnosis : "diagnoses"
    Admission |o--o{ Diagnosis : "diagnoses"
    Visit ||--o| VisitNote : "note"
    VisitNote ||--o{ Recall : "date revisions"
    Recall |o--o{ Visit : "explicit bookings (at most one active)"
    CustomUser |o--o{ Recall : "created_by / resolved_by"
    Doctor ||--o{ WorkingHours : "working_hours"
    Doctor ||--o{ Leave : "leaves"
    Visit |o--o{ ClinicalMeasurement : "measurements"
```

## Notes

- Fields marked **`encrypted`** use `django-encrypted-model-fields` and are stored ciphertext-only in the database, including patient CNP, contact and insurance details.
- A valid CNP can fill a missing date of birth and sex on the patient form without overriding supplied values. For CNPs whose century is not encoded, the date of birth is not inferred; sex is not inferred from a CNP starting with 9.
- `Encounter` represents a scheduled booking in a `Room` (examination room for visits, bed in ward room for admissions). Every `Room` tracks its scheduled bookings via `room.encounters`. `Encounter` enforces non-overlapping bookings via validation logic and constraints (`start_time < end_time` and XOR on `visit`/`admission`).
- `Visit.status` workflow: `scheduled` → `checked_in` → `in_progress` → `completed`, plus `cancelled` / `no_show` (allowed moves are in `Visit.TRANSITIONS`, applied with `Visit.set_status()`; backward moves undo mis-clicks). Cancelled and no-show visits keep their `Encounter` (still in history and on the calendar) but are excluded from conflict checks, so their slot can be rebooked. Reinstating one re-runs conflict detection.
- `Visit.room` is limited to examination rooms (`room_type = 'examination'`) and is mandatory. `Visit.duration` is mandatory with a default of 30 minutes.
- `Admission.bed` is mandatory and limited to ward rooms. `Admission.duration` is mandatory with a default of 12 hours. `discharge_date` is mandatory and auto-computed if omitted on the form.
- `Bill` has a database-level `CheckConstraint` (`bill_requires_single_encounter`) that enforces exactly one of `visit` or `admission` to be set (the XOR relationship shown above).
- `Bed.room` is limited to rooms with `room_type = 'ward'` via `limit_choices_to`.
- `Bill.invoice_number` is assigned on first save from `InvoiceCounter` (row locked with `select_for_update`), so numbers stay unique and are never reused, even after deletions. Bills that existed before numbering was introduced were numbered in `created_at` order.
- `Bill.status` workflow: `unpaid` → `paid` (sets `paid_at` and `payment_method`) or `cancelled`; `paid` → `cancelled`. Paid bills cannot be edited, only cancelled; cancelled bills are final and keep their invoice number. Enforced in `Bill.save()`/`Bill.clean()` and a `CheckConstraint` (`bill_paid_requires_payment_details`). Only unpaid bills can be deleted. `Bill.patient`, `Bill.visit` and `Bill.admission` use `on_delete=PROTECT_FINALIZED_BILLS`: deleting a patient, visit or admission cascades to its unpaid bills but raises `ProtectedError` (and deletes nothing) if any of its bills are paid or cancelled.
- `MedicationPlan` is a one-to-one extension of `Patient` — created on demand, at most one per patient.
- `ClinicalMeasurement` stores key cardiology-relevant clinical and biometric parameters per patient. All measurement value fields are optional (nullable) except `patient` and `measured_at`. `sequence` is auto-assigned per patient on first save as the highest existing sequence + 1 (numbers freed by deletions are never reused).
- `Allergy` (#60) records a patient's allergies and intolerances. They show as a red banner on every patient page and on the forms that pick a patient, and a medication whose name matches a substance (case-insensitive text match, either way round) needs an explicit confirmation before it is saved. The substance is encrypted, so matching and sorting (most severe first) happen in Python.
- `DiagnosisCode` (#61) is ICD-10 reference data, seeded by migration `0020` with about 150 common cardiology codes and comorbidities. `name` shows `name_ro` in Romanian when set, else `name_en`. Untick `is_active` in the admin to stop offering a code; codes in use can't be deleted (`PROTECT`).
- `Diagnosis` (#61) is an entry on the patient's problem list. It can be linked to the visit or admission it came from (one at most, and only the patient's own); deleting that visit or admission keeps the diagnosis. Active problems show on the patient Overview.
- `Recall` (#137) is one revision of a note's follow-up date. At most one per note is open. `Visit.recall` links a booking explicitly, with at most one booking per recall that is not cancelled or no-show. Migration `0025` creates open recalls for existing follow-up dates without inferring bookings.
- `VisitNote` (#62) holds the structured consultation notes for one visit, one at most. The reason for the visit stays on `Visit.reason` (written when booking, and editable from the notes page). The note is created the first time the notes page is saved, not when it is opened. Vitals typed on the notes page are saved as a `ClinicalMeasurement` linked to the visit (`ClinicalMeasurement.visit`); later saves update that same measurement. Deleting a visit deletes its note and keeps its measurements.
- `WorkingHours` and `Leave` (#67) hold a doctor's weekly hours (several blocks a day allowed, no overlaps) and days away. A new visit, or one moved to another doctor or time, must fit inside one block of its doctor's hours on that day (clinic time zone) and not fall on their leave. A doctor with no hours has no restriction. Admissions don't check them, as admissions never block the doctor. Both are managed in the admin on the doctor's page; `manage.py seed_working_hours` gives doctors without hours Monday–Friday 08:00–16:00.
- `Doctor.user` optionally links a doctor to a login. Accounts without a `Doctor` record (e.g. receptionists) are normal. `created_by` (on `Visit`, `Admission`, `Bill`, `ClinicalMeasurement`, `Allergy`, `Diagnosis`) records the account that created the record — who booked it, not who treats the patient — and is `SET_NULL` if the account is deleted. Attribution only, not permissions.
- All core domain models carry `HistoricalRecords()` from `django-simple-history` for full change history; `HistoryRequestMiddleware` stores the acting user in each row's `history_user`.
- `ClinicProfile` (#134) requires a display name for setup. Other fields are optional pending clinic confirmation of issuance rules. Use `ClinicProfile.header_context()` for new documents only; retain the issued output rather than regenerating archives from current settings.
- `AuditLog` is immutable — no update or delete operations are permitted through any interface.
