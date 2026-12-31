# Agent Instructions for Cardiology Desk

## What This App Is

A HIPAA-aware Django patient registry. Server-rendered templates only — no REST API, no JS framework. Deployed on Railway with PostgreSQL; SQLite in development.

## Non-Negotiable Security Rules

1. Never remove `AuditLoggingMiddleware` from `MIDDLEWARE` in `settings.py`.
2. Never replace encrypted PHI fields (`EncryptedTextField`, `EncryptedDateField`) with plain text fields.
3. Never expose `SECRET_KEY` or `FIELD_ENCRYPTION_KEY` in code, tests, logs, or documentation.
4. Never remove `LoginRequiredMixin` from any view that touches patient, visit, admission, billing, or medication data. The only unauthenticated views are `HomePageView` and `AboutPageView`. (`DeskView` became the login-required dashboard in #46.)
5. Never allow `AuditLog` records to be edited or deleted through any interface. `AuditLogAdmin` must remain fully read-only.

## Core Data Principles

- **PHI encryption**: All sensitive patient fields use `django-encrypted-model-fields` at the model level. Never store plaintext PHI.
- **Age is derived, never stored**: `Patient.computed_age` computes age at runtime — no age/dob field in the DB stores raw values (date_of_birth is encrypted).
- **Model history is mandatory**: Every domain model registers `HistoricalRecords` and is registered with `SimpleHistoryAdmin`.
- **Audit logging covers all sensitive endpoints**: `AuditLoggingMiddleware` is deny-by-default: it logs every authenticated request to a view in the `registryform.views` package (any of its modules), plus admin pages under `/admin/registryform/`. New views are covered automatically. Only add a URL name to `AUDIT_EXEMPT_URL_NAMES` (currently `home` and `about`) if the page never shows patient data, and never exempt a view that does. `AuditLoggingCoverageTests` requests every registry URL and fails if one is not logged.

## Domain Model Principles

- **Bill XOR enforcement**: `Bill` requires exactly one of `visit` or `admission` (never both, never neither). Enforce at **both** the DB `CheckConstraint` level and `model.clean()` — never rely on one alone. `Bill.clean()` also cross-validates the linked encounter belongs to the selected patient.
- **Room-type constraints**: `Visit.room` is limited to examination rooms, `Bed.room` is limited to ward rooms — enforced at the FK level via `limit_choices_to`. Don't relax these.
- **Visit and Admission have mandatory time defaults**: `Visit.duration`=30min, `Admission.duration`=12h. `Admission.discharge_date` is auto-computed from `admission_date + duration` (and vice versa) in both `AdmissionForm.clean()` and `Admission.save()`. To end a stay early, use `Admission.discharge()` (the "Discharge now" button posts to `admission_discharge`); it only works while the patient is in the ward (`Admission.is_current`). On the schedule, admissions are all-day bars and visits keep the time grid.
- **Encounter is the scheduling backbone**: `Visit.save()` and `Admission.save()` auto-create/update an `Encounter` record with conflict detection (room/bed/doctor/patient overlap). A doctor only clashes with their own overlapping visits: admissions block the bed and the patient, never the doctor, because a doctor caring for inpatients still sees outpatients. Deleting a visit or admission cascades to delete its encounter. Encounter enforces XOR between visit and admission, and `start_time < end_time`, via `CheckConstraint`. Cancelled and no-show visits (`Visit.INACTIVE_STATUSES`) keep their encounter but are excluded from conflict checks in `Encounter.check_conflicts()`; change visit status only through `Visit.set_status()`, which enforces `Visit.TRANSITIONS` and re-checks conflicts when reinstating.
- **Patients are archived, never deleted from the app (#52)**: medical and billing records must be retained, so the app has no patient delete. `Patient.archive(user)` sets `is_archived`/`archived_at`/`archived_by` and is refused while the patient has upcoming visits or a current or future admission (`Patient.upcoming_bookings()`); `restore()` undoes it. Archived patients keep all their records, are hidden from the patient list unless `?archived=1`, and can't get new visits or admissions (`validate_patient_bookable` in `Visit.clean()`/`Admission.clean()`; `Patient.objects.bookable()` for the patient pickers). Their existing bookings can still be edited. Hard delete is admin-only; don't add it back to the app. Use `Patient.objects.active()` wherever a screen offers patients for new work.
- **Allergies are a safety warning (#60)**: `Allergy` (substance, reaction, severity) is shown as a red banner on every patient page (`patient_allergies` from `PatientTabMixin`, rendered by `includes/allergy_banner.html` in the patient header), on the medication forms, and on any form with the patient picker (`PatientDatalistMixin` adds each patient's allergies, `patient-search.js` shows them once a patient is chosen). A medication whose name matches an allergy (`Allergy.matches()`) can only be saved after ticking the confirmation box on `MedicationEntryForm`; don't remove that step. Substances are encrypted, so match and sort in Python, never in the database.
- **Diagnoses use ICD-10 codes (#61)**: `DiagnosisCode` is reference data (seeded in migration `0020`, extended in the admin; retire a code with `is_active`, never delete one in use). `Diagnosis` is a problem-list entry for a patient, optionally linked to one of that patient's visits or admissions. Pick codes with `includes/code_search_field.html` (and `static/js/code-search.js`), not a plain `<select>`. Add a diagnosis from a visit or admission with `diagnosis_new` and `?visit=`/`?admission=`.
- **Consultation notes (#62)**: `visit/<pk>/notes/` (`visit_notes`) holds the structured notes for a visit in `VisitNote` (one per visit, every section encrypted). The reason for the visit stays on `Visit.reason`, because reception writes it when booking. The page creates nothing until it is saved, so don't add `get_or_create` to its GET. Vitals typed there are saved as one `ClinicalMeasurement` linked to the visit (`ClinicalMeasurement.visit`); later saves update it, and a visit without vitals gets none. Links that should come back to the notes page pass `?next=`; read it with `_query_next_url`/`_next_url`, never trust it raw.
- **Working hours and leave (#67)**: `WorkingHours` (doctor, weekday, start, end; several blocks a day) and `Leave` (doctor, first and last day, reason) live in `models/resources.py` and are edited in the admin on the doctor's page. `Visit.clean()` calls `doctor_unavailable_reason()` for new visits and visits moved to another doctor or time; unchanged visits stay editable. A doctor with no hours has no restriction, so never seed hours in a migration; use `manage.py seed_working_hours`. Admissions don't check hours. With one doctor picked, the schedule shades their off-hours and leave as background events (`_availability_events`).
- **Follow-up recalls (#137)**: `VisitNote.save()` turns a changed `follow_up_date` into a `Recall` (never update the date with `QuerySet.update()`). A booking clears a recall only through `Visit.recall`, set by `visit_new?recall=`. Cancelled, no-show and past still-`scheduled` bookings bring it back to the queue at `desk/follow-ups/`. Closed recalls (completed, declined, superseded) keep their actor and date; don't rewrite them when the date changes. The queue never shows clinical text.
- **Investigations (#142)**: `visit/<pk>/investigations/` registers in-house studies; the patient always comes from the visit. Change a study only through `Investigation.perform()`, `release()`, `cancel()` and `hand_over()`, which enforce `requested → performed → report_available` (or `cancelled`, with a reason). A report needs a reference; the reference and cancellation reason are encrypted. Never delete a study: the admin is read-only, and a visit with studies can't be deleted or moved to another patient. Cancelling a visit leaves its studies unchanged. Keep `submission_id`, which stops double submissions.
- **MedicationPlan is auto-created**: `MedicationPlanView` uses `get_or_create` — there is intentionally no separate "create plan" flow. This pattern applies to any one-to-one patient extension.

## Authentication Principles

- `AUTH_USER_MODEL` is `accounts.CustomUser` — do not change this.
- Registration is token-gated: an admin must create a `RegistrationToken` before a new user can register. Tokens expire 7 days after they are issued (`REGISTRATION_TOKEN_LIFETIME`). `CustomRegisterView` claims the token with a conditional update (`filter(is_used=False, ...).update(is_used=True)`) and creates the account in the same transaction, so a token is used at most once, even by simultaneous registrations. Keep both.
- Login accepts username **or** email (handled by `CustomLoginForm`).
- Failed logins are recorded in `accounts.FailedLoginAttempt` (read-only in the admin, never stores the password). After 5 failures within 15 minutes an account is locked until 15 minutes pass with no attempts (`accounts/login_throttle.py`). Counts are per account, so username and email share one count; a successful login resets it.
- Logout is POST only. Any logout control must be a form with `{% csrf_token %}`, never a link.

## Authorization Policy (Deliberate Decision)

By explicit design decision, this application uses a **flat access model**: all authenticated users (doctors and supporting staff) have identical access rights to all patient, visit, admission, billing, medication, and schedule data. This is intentional — in a single-clinic setting, clinical and support staff are equally trusted and cross-trained, and role-splitting would add friction without adding safety.

Implications of this decision:

- `LoginRequiredMixin` is the only authorization gate on data views. Do not add per-role restrictions without revisiting this decision.
- Because every account has full PHI access, **registration tokens are all-access passes**. Only issue `RegistrationToken`s to vetted clinic staff; token issuance is a deliberate trust act, not a routine step.
- If the clinic ever hires non-clinical staff, adds a patient portal, or must prove record-level access separation for compliance, this model must be revisited — the agreed fallback is a single `staff` group used as a gate plus restricted delete rights.
- Document any future change to this policy here.

**Decision (2026-11, #69): receptionists/secretaries are in scope of the flat model.** The clinic may have one or more receptionists or secretaries who schedule visits and admissions. They are treated as trusted support staff with the same full access as everyone else, including clinical text (medical history, visit and admission notes, medication). This was a deliberate choice over a reception-only role. Consequences:

- Not every account is a doctor. `Doctor.user` is an optional one-to-one link; receptionist accounts have no `Doctor` record. Never assume `request.user.doctor_profile` exists.
- Record **who did it** against the user account, not a `Doctor`: `created_by` on `Visit`, `Admission`, `ClinicalMeasurement`, `Bill`, `Allergy` and `Diagnosis` (set by `CreatedByMixin` in create views and by the admin), and `history_user` on every history row (via `simple_history`'s `HistoryRequestMiddleware`). `created_by` is attribution only, never a permission check.
- Screens that default to "my" data (e.g. a "my day" view) must fall back to clinic-wide data for users without a `Doctor` record.

## View and Form Principles

- All data views use class-based generic views (`CreateView`/`UpdateView`/`DeleteView`/`ListView`).
- Apply `LoginRequiredMixin` and `SuccessMessageMixin` to all create/edit views. Set `success_message`.
- Apply `PatientDatalistMixin` to any view whose template needs a patient autocomplete datalist.
- Create/edit views pre-populate `patient`, `visit`, and `admission` from `?query` params to support cross-page linking. Check the view's existing `get_initial` before removing this.
- Every form that picks a patient uses the type-to-search picker: a hidden `PatientChoiceField` plus `{% include "includes/patient_search_field.html" %}` and `PatientDatalistMixin` on the view. Don't add a plain patient `<select>`.
- Lists show the newest records first (patients by last name). Lists with a date filter use `DateRangeFilterMixin` (`?from=`/`?to=`); paginated lists get their page links from `PaginationContextMixin` (included in `SearchableListMixin` and `PatientTabMixin`). On phones, hide less important table columns with `d-none d-md-table-cell` so the status and actions stay visible.
- English dates use our formats in `cardiologydesk/formats/en/` (24-hour, `Y-m-d` short dates, Monday-first weeks); use the named formats (`SHORT_DATETIME_FORMAT` etc.) rather than new hard-coded ones.
- `VisitForm` filters room choices to examination rooms; `AdmissionForm` includes a `duration` field (optional, auto-computed alongside discharge_date).
- `ClinicalMeasurement`, `Visit`, and `Admission` views follow the same CBV patterns with `?patient=` pre-population.
- **Patient page (#55)**: `patient/<pk>/` (`patient_detail`) is the patient's home: an overview plus tabs for visits, admissions, measurements, medication, bills, allergies and diagnoses. New tabs go at the end. Every tab uses `PatientTabMixin` (loads the patient from `patient_pk`, builds the tabs) and starts with `{% include "includes/patient_header.html" %}`. To add a tab, add a view with the mixin, a `patient/<int:patient_pk>/…/` URL, and an entry in `PATIENT_TABS`. The edit page (`patient_edit`) holds only the form. Wherever a page shows a patient's name in a list, link it to `patient_detail`, and send "Patient" links and post-save redirects there.

## Code Layout

`registryform` keeps its models, views and tests in packages with one module per area (#92):

| Area | `models/` | `views/` | `tests/` |
|---|---|---|---|
| Shared helpers | `common.py` (`created_by_field`, date helpers) | `mixins.py` (`PatientTabMixin`, `PatientDatalistMixin`, `CreatedByMixin`, `SearchableListMixin`, `PaginationContextMixin`, `DateRangeFilterMixin`, `ProtectedDeleteMixin`), `params.py` (`_query_id`, `_next_url` and other query-string parsing) | |
| Patients | `patients.py` | `patients.py` | `test_patients.py` |
| Doctors, rooms, beds, working hours and leave | `resources.py` | | `test_resources.py`, `test_working_hours.py` |
| Visits, admissions, encounters | `scheduling.py` | `visits.py`, `admissions.py`, `schedule.py` | `test_visits.py`, `test_admissions.py`, `test_scheduling.py` |
| Billing | `billing.py` | `billing.py` | `test_billing.py` |
| Medication | `medication.py` | `medication.py` | `test_allergies.py` (allergy check) |
| Allergies | `allergies.py` | `allergies.py` | `test_allergies.py` |
| Diagnoses | `diagnoses.py` | `diagnoses.py` | `test_diagnoses.py` |
| Consultation notes | `visit_notes.py` | `visit_notes.py` | `test_visit_notes.py` |
| Follow-up recalls | `recalls.py` | `recalls.py` | `test_recalls.py` |
| Investigations | `investigations.py` | `investigations.py` | `test_investigations.py` |
| Clinical measurements | `measurements.py` | `measurements.py` | `test_measurements.py` |
| Audit log | `audit.py` | | `test_audit.py` |
| Public pages, dashboard | | `pages.py`, `desk.py` | `test_desk.py` |

Other test modules: `test_forms.py` (form rendering and save flows), `test_navigation.py` (site and row menus), `test_attribution.py` (`created_by`/`history_user`), `test_query_params.py`, `test_migrations.py`.

- Put new code in the module for its area, or add a module; don't recreate a catch-all file.
- `models/__init__.py` re-exports every model and helper, so import from `registryform.models` (migration `0005` refers to `registryform.models.PROTECT_FINALIZED_BILLS`). A new model module must be imported there, or Django won't see the model.
- `views/__init__.py` re-exports the public views for `urls.py`. Import private helpers from their module, e.g. `from registryform.views.params import _query_id`.

## Schema Documentation

`docs/schema.md` contains the authoritative Mermaid ER diagram for all models and their relationships. Read it before writing queries, views, or forms. Keep it in sync with every model change.

## Development Commands

All commands run from `cardiologydesk/` (the inner directory containing `manage.py`).

`DEBUG` is **off by default** (#89). Prefix development commands with `DEBUG=1` (e.g. `DEBUG=1 python manage.py runserver`); without it, settings refuse to load unless `SECRET_KEY`, `FIELD_ENCRYPTION_KEY` and `DATABASE_URL` are set. `python manage.py test` is the exception: the test runner defaults to the development settings. With `DEBUG=1` a hardcoded fallback encryption key in `settings.py` is used automatically — never use that key in production.

Production security settings (HTTPS redirect, secure cookies, HSTS) apply whenever `DEBUG` is off, and sessions expire after 30 minutes of inactivity in every mode. Don't weaken these; `ProductionSettingsTests` runs `check --deploy` against them.

### Dependencies

`requirements.txt` (repo root) holds the runtime dependencies Railway installs; add a package there only if the app needs it at runtime. Development tools (ruff, coverage, type stubs) go in `requirements-dev.txt`, which includes the runtime file:

```bash
pip install -r requirements-dev.txt
```

### Lint

Ruff is configured in `pyproject.toml` (repo root) and must pass. Migrations are excluded.

```bash
ruff check
ruff check --fix   # safe fixes, e.g. import order and unused imports
```

### Tests

```bash
python manage.py test
python manage.py test registryform
python manage.py test registryform.tests.test_patients
python manage.py test registryform.tests.test_patients.PatientListViewTest
```

Always run tests and `ruff check` after changing models, views, or forms.

### Migrations

```bash
DEBUG=1 python manage.py makemigrations
DEBUG=1 python manage.py migrate
DEBUG=1 python manage.py migrate --check
```

### Development Server

```bash
DEBUG=1 python manage.py runserver
```

### Django Shell

```bash
DEBUG=1 python manage.py shell
```

### Create Superuser

```bash
DEBUG=1 python manage.py createsuperuser
```

### Translations

```bash
DEBUG=1 python manage.py makemessages -l ro
DEBUG=1 python manage.py compilemessages
```

Translation files live in `cardiologydesk/locale/ro/`.

## Working Conventions

- **Clean code conventions:** Parse query-string values with the shared parsing helpers; don't repeat strings, durations, messages or formulas. Put display formatting such as `full_name` on models, not in templates. Use `TextChoices` instead of string literals, name new fields in snake_case for what they hold, and follow the newest pattern in the codebase rather than the oldest.
- Match existing style in models, views, forms, templates, and tests.
- Keep changes minimal and focused on the task.
- Templates extend `base.html`, use vendored third-party assets from `static/vendor/` (e.g. Bootstrap, FullCalendar, or any other library as needed), and include `{% csrf_token %}` in every POST form.
- Navigation is the site menu in `includes/site_menu.html` (behaviour in `static/js/site-menu.js`). When adding a page, link it there and add its URL name to `NAV_SECTIONS` in `registryform/context_processors.py` so its section is highlighted. Icons come from the vendored Bootstrap Icons (`bi bi-*`).
- The look comes from the theme at the top of `static/css/site.css`, built only from Bootstrap CSS variables. Never edit the vendored Bootstrap. Use Bootstrap classes and theme variables rather than hard-coded colours, and keep `Visit.STATUS_STYLES` (calendar colours) in line with the palette.
- Auth URLs are namespaced `accounts:` and live under `/accounts/`.
- i18n: use `gettext_lazy as _` in models and forms; Romanian translations live in `cardiologydesk/locale/ro/`.