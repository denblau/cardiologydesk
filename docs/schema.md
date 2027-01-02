# Cardiology Desk – Model Schema

This diagram is a reference for the application models in [`registryform/models/`](../cardiologydesk/registryform/models/) and [`accounts/models.py`](../cardiologydesk/accounts/models.py). It omits generated history models, Django's built-in tables, and inherited user group and permission joins. Consult the Django models and migrations for exact field definitions and database constraints. Update this document when the models or workflows change.

- [Ownership and enforcement](#ownership-and-enforcement)
- [Booking, consultation and follow-up](#booking-consultation-and-follow-up)
- [Field and model notes](#notes)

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
        int created_by_id FK "nullable, SET_NULL"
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
        int visit_id FK "nullable, one-to-one, XOR admission_id"
        int admission_id FK "nullable, one-to-one, XOR visit_id"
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

    Investigation {
        int id PK
        int visit_id FK "PROTECT; the patient comes from the visit"
        string kind "resting_ecg | echo | holter | abpm | exercise_ecg"
        int ordering_doctor_id FK "PROTECT"
        int reviewer_id FK "PROTECT"
        datetime requested_at
        int created_by_id FK "nullable, CustomUser"
        uuid submission_id "unique per visit, stops double submission"
        string status "requested | performed | report_available | cancelled"
        datetime performed_at "nullable"
        int performer_id FK "nullable, PROTECT"
        encrypted report_reference "blank until a report is available"
        encrypted cancellation_reason "blank unless cancelled"
    }

    ECGReport {
        int id PK
        int study_id FK "PROTECT, resting ECG"
        datetime performed_at
        int performer_id FK "nullable, PROTECT"
        int reporting_doctor_id FK "PROTECT"
        int measurement_id FK "nullable, PROTECT"
        encrypted rhythm
        int heart_rate "nullable, bpm"
        int axis "nullable, degrees"
        int pr_interval "nullable, ms"
        int qrs_duration "nullable, ms"
        int qt_interval "nullable, ms"
        int qtc_interval "nullable, ms"
        encrypted correction_method
        encrypted st_t
        encrypted interpretation
        int created_by_id FK "nullable, SET_NULL"
        datetime created_at
        datetime released_at "null for drafts"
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

    CustomUser |o--o{ RegistrationToken : "created_by"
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
    Visit     |o--o| Encounter        : "visit (XOR admission)"
    Admission |o--o| Encounter        : "admission (XOR visit)"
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
    CustomUser |o--o{ Recall : "created_by"
    CustomUser |o--o{ Recall : "resolved_by"
    Doctor ||--o{ WorkingHours : "working_hours"
    Doctor ||--o{ Leave : "leaves"
    Visit |o--o{ ClinicalMeasurement : "measurements"
    Visit ||--o{ Investigation : "investigations"
    Doctor ||--o{ Investigation : "ordering_doctor"
    Doctor ||--o{ Investigation : "reviewer"
    Doctor |o--o{ Investigation : "performer"
    CustomUser |o--o{ Investigation : "created_by"
    Investigation ||--o{ ECGReport : "tracing revisions"
    ClinicalMeasurement |o--o{ ECGReport : "comparison"
    Doctor ||--o{ ECGReport : "reporting_doctor"
    Doctor |o--o{ ECGReport : "performer"
    CustomUser |o--o{ ECGReport : "created_by"
```

## Ownership and enforcement

| Record | Source of truth | Database constraints | Application rules and deletion |
| --- | --- | --- | --- |
| Scheduling | `Visit` and `Admission` own their bookings. `Encounter` copies patient, doctor, resource and time data for calendar and conflict queries. Change the source booking, not the derived row. | Each `Encounter` has exactly one source (visit or admission), each source has at most one `Encounter`, and start precedes end. | Overlap checks and room or bed types are application rules, not database guarantees. Deleting the source booking cascades to its `Encounter`. |
| Notes and follow-up | `VisitNote` owns the recommendation. Each `Recall` records a revision of its due date. A separate `Visit` owns the follow-up booking status. | At most one note per visit, one open recall per note, and one linked booking per recall that is neither cancelled nor a no-show. | Explicit bookings must belong to the same patient. Deleting the source visit deletes its note and recall rows but retains recall history; linked appointments remain with their recall reference cleared. |
| Measurements and diagnoses | These are patient records. An optional link to a visit or admission, where supported, gives context rather than ownership. | Measurement sequence is unique per patient. | Deleting the linked booking clears the context link rather than deleting the clinical record. |
| Billing | A `Bill` links to a visit or admission and stores a separate patient reference. | Exactly one booking link is required; paid bills require payment details. | `Bill.clean()` checks that patient and booking agree. Paid or cancelled bills block deletion of the linked patient or booking. The total uses the current consultation-code price, so editing the catalog can change the total shown for an old bill, even if it is paid. |

## Booking, consultation and follow-up

1. **Book.** Staff create a `Visit` in an examination room or an `Admission` in a ward bed. The booking produces an `Encounter` for the calendar and conflict checks. The linked `Doctor`, if any, is the provider; the user account that booked it is recorded for attribution, not permissions.
2. **See the patient.** Staff advance the visit through check-in, in progress and completion. Saving consultation notes creates or updates the `VisitNote`; opening the page creates nothing. Vitals are stored separately in `ClinicalMeasurement`. Completing the visit does not finalize the note.
3. **Recommend and book a follow-up.** Saving a new follow-up date creates an open `Recall`. **Desk → Follow-ups** shows recalls needing action, with Europe/Bucharest due-date badges and no clinical text. **Book follow-up** opens the existing visit form and explicitly links the new appointment to the recall. The booking normally hides the recall from the queue without closing it. An unrelated appointment has no effect.
4. **Handle exceptions.** Cancellation or no-show frees the slot and returns an open recall to the queue. An appointment from before today that is still marked *scheduled* appears for review, but staff must update its status before rebooking. Completing the linked visit closes an open recall. Staff can also record completion, decline or supersession from the queue. Changing the recommended date supersedes the old open recall without cancelling its appointment; clearing the date supersedes it without creating a new recall. Archived patients are excluded from the queue, not erased from history.

5. **Investigations (#142).** Studies are requested from the visit and each has its own lifecycle: `requested` → `performed` → `report_available`, with `cancelled` possible until a report is available. A report reference is required to mark a report available; exam details and the reference can be corrected, and history keeps each change with the acting account. A repeat ECG is a separate study. Cancelling the visit does not cancel its studies. A visit with studies can't be deleted or moved to another patient.

6. **Resting ECG (#145).** From a performed resting ECG, save a draft or release an interpretation. Each save adds a revision with the exam time and performer as recorded then. Release calls `Investigation.release()` and leaves the reviewer assigned for #143. The current result is the newest released revision, not a later draft. A same-patient measurement link compares heart rate, PR, QRS and QTc without copying missing values or updating notes. Staff must confirm differences. Linked measurements cannot be deleted or moved to another patient.

## Notes

- Fields marked **`encrypted`** use `django-encrypted-model-fields` and are stored ciphertext-only in the database, including patient CNP, contact and insurance details.
- A valid CNP can fill a missing date of birth and sex on the patient form without overriding supplied values. For CNPs whose century is not encoded, the date of birth is not inferred; sex is not inferred from a CNP starting with 9.
- `Encounter.check_conflicts()` checks relevant room, bed, doctor and patient overlaps. An admission can block its bed and patient, but not its doctor. Room calendars read `room.encounters`.
- `Visit.status` workflow: `scheduled` → `checked_in` → `in_progress` → `completed`, plus `cancelled` / `no_show` (allowed moves are in `Visit.TRANSITIONS`, applied with `Visit.set_status()`; backward moves undo mis-clicks). Cancelled and no-show visits keep their `Encounter` (still in history and on the calendar) but are excluded from conflict checks, so their slot can be rebooked. Reinstating one re-runs conflict detection.
- `Visit.room` is limited to examination rooms (`room_type = 'examination'`) and is mandatory. `Visit.duration` is mandatory with a default of 30 minutes.
- `Admission.bed` is mandatory and limited to ward rooms. `Admission.duration` is mandatory with a default of 12 hours. `discharge_date` is mandatory and auto-computed if omitted on the form.
- `Bill` has a database-level `CheckConstraint` (`bill_requires_single_encounter`) that enforces exactly one of `visit` or `admission` to be set (the XOR relationship shown above).
- `Bed.room` is limited to rooms with `room_type = 'ward'` via `limit_choices_to`.
- `Bill.invoice_number` is assigned on first save from `InvoiceCounter` (row locked with `select_for_update`), so numbers stay unique and are never reused, even after deletions. Bills that existed before numbering was introduced were numbered in `created_at` order.
- `Bill.status` workflow: `unpaid` → `paid` (sets `paid_at` and `payment_method`) or `cancelled`; `paid` → `cancelled`. Paid bills cannot be edited, only cancelled; cancelled bills are final and keep their invoice number. Enforced in `Bill.save()`/`Bill.clean()` and a `CheckConstraint` (`bill_paid_requires_payment_details`). Only unpaid bills can be deleted. `Bill.patient`, `Bill.visit` and `Bill.admission` use `on_delete=PROTECT_FINALIZED_BILLS`: deleting a patient, visit or admission cascades to its unpaid bills but raises `ProtectedError` (and deletes nothing) if any of its bills are paid or cancelled.
- `MedicationPlan` is a one-to-one extension of `Patient` — created on demand, at most one per patient.
- `ClinicalMeasurement` stores clinical and biometric parameters per patient. The measurement values are nullable. `sequence` is auto-assigned per patient on first save as the highest existing sequence + 1. Deleting the highest-numbered row can allow that number to be reused.
- `Allergy` (#60) records a patient's allergies and intolerances. They show as a red banner on every patient page and on the forms that pick a patient, and a medication whose name matches a substance (case-insensitive text match, either way round) needs an explicit confirmation before it is saved. The substance is encrypted, so matching and sorting (most severe first) happen in Python.
- `DiagnosisCode` (#61) is ICD-10 reference data, seeded by migration `0020` with about 150 common cardiology codes and comorbidities. `name` shows `name_ro` in Romanian when set, else `name_en`. Untick `is_active` in the admin to stop offering a code; codes in use can't be deleted (`PROTECT`).
- `Diagnosis` (#61) is an entry on the patient's problem list. It can be linked to the visit or admission it came from (one at most, and only the patient's own); deleting that visit or admission keeps the diagnosis. Active problems show on the patient Overview.
- `Recall` (#137) is one revision of a note's follow-up date. At most one per note is open. `Visit.recall` links a booking explicitly, with at most one booking per recall that is not cancelled or no-show. Migration `0025` creates open recalls for existing follow-up dates without inferring bookings.
- `VisitNote` (#62) holds the structured consultation notes for one visit, one at most. The reason for the visit stays on `Visit.reason` (written when booking, and editable from the notes page). The note is created the first time the notes page is saved, not when it is opened. Vitals typed on the notes page are saved as a `ClinicalMeasurement` linked to the visit (`ClinicalMeasurement.visit`); later saves update that same measurement. Deleting a visit deletes its note and keeps its measurements.
- `WorkingHours` and `Leave` (#67) hold a doctor's weekly hours (several blocks a day allowed, no overlaps) and days away. A new visit, or one moved to another doctor or time, must fit inside one block of its doctor's hours on that day (clinic time zone) and not fall on their leave. A doctor with no hours has no restriction. Admissions don't check them, as admissions never block the doctor. Both are managed in the admin on the doctor's page; `manage.py seed_working_hours` gives doctors without hours Monday–Friday 08:00–16:00.
- `Doctor.user` optionally links a doctor to a login. Accounts without a `Doctor` record (e.g. receptionists) are normal. `created_by` (on `Visit`, `Admission`, `Bill`, `ClinicalMeasurement`, `Allergy`, `Diagnosis`) records the account that created the record — who booked it, not who treats the patient — and is `SET_NULL` if the account is deleted. Attribution only, not permissions.
- All core domain models carry `HistoricalRecords()` from `django-simple-history` for full change history; `HistoryRequestMiddleware` stores the acting user in each row's `history_user`.
- `ClinicProfile` (#134) requires a display name for setup. Other fields are optional pending clinic confirmation of issuance rules. Use `ClinicProfile.header_context()` for new documents only; retain the issued output rather than regenerating archives from current settings.
- `AuditLog` is read-only through the application and Django admin. The database does not enforce immutability.
