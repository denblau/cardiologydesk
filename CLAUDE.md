# Claude Instructions for Cardiology Desk

## Project Overview

Cardiology Desk is a HIPAA-aware Django patient registry application. It is a traditional server-rendered app using Django templates and Bootstrap 5. There is no REST API and no JavaScript framework.

Key requirements:
- Sensitive patient data must remain encrypted at the field level.
- Every authenticated request touching patient, visit, or admission resources must remain audit logged.
- Model change history must remain enabled.
- Patient, visit, admission, billing, and medication views must remain authenticated.

## Repository Structure

```
cardiologydesk/           ← project root (git root)
├── CLAUDE.md             ← this file
├── HIPAA_COMPLIANCE.md   ← compliance notes
├── Procfile              ← Railway / gunicorn entrypoint
├── railway.toml          ← Railway deployment config
├── requirements.txt
├── docs/
│   └── schema.md         ← Mermaid ER diagram for all models
└── cardiologydesk/       ← Django project directory (manage.py lives here)
    ├── manage.py
    ├── cardiologydesk/   ← Django settings & root URL config
    │   ├── settings.py
    │   └── urls.py
    ├── registryform/     ← core domain app
    │   ├── models.py
    │   ├── views.py
    │   ├── forms.py
    │   ├── urls.py
    │   ├── middleware.py
    │   ├── admin.py
    │   ├── tests.py
    │   ├── migrations/
    │   └── templates/
    │       ├── base.html
    │       └── registryform/
    ├── accounts/         ← custom user / auth app
    │   ├── models.py
    │   ├── views.py
    │   ├── forms.py
    │   ├── urls.py
    │   ├── tests.py
    │   └── templates/accounts/
    ├── locale/ro/        ← Romanian translations
    └── static/           ← vendored Bootstrap + site CSS/JS
```

## Technology Stack

- Django 5.2.9
- Python 3.11
- SQLite (development) / PostgreSQL (production via `DATABASE_URL`)
- Django templates + Bootstrap 5 (vendored)
- `django-encrypted-model-fields` — field-level PHI encryption
- `django-simple-history` — model change history
- `whitenoise` — static file serving in production
- `gunicorn` — WSGI server

All Python dependencies are pinned in `requirements.txt`.

## Domain Models

### Patient
- `firstname`, `lastname` — plain `CharField`.
- `medicalhistory` — `EncryptedTextField` (PHI).
- `dateofbirth` — `EncryptedDateField` (PHI).
- `registration_date` — auto timestamp (`timezone.now`).
- `computed_age` — `@property`, derived from `dateofbirth`; never stored.
- `history = HistoricalRecords()`.

### Doctor
- `firstname`, `lastname`, `specialization`.
- `specialization` choices: `'General'`, `'Cardiologist'`. No others.
- `history = HistoricalRecords()`.

### Room
- `name`, `location` (optional), `room_type`.
- `room_type` choices: `'examination'`, `'ward'`. No others.
- `history = HistoricalRecords()`.

### Bed
- `label`, `room` FK to `Room` (CASCADE, ward rooms only via `limit_choices_to={'room_type': 'ward'}`).
- `history = HistoricalRecords()`.

### Visit
- `patientnumber` FK to `Patient` (CASCADE).
- `details` — `EncryptedTextField` (PHI).
- `creationdate` — auto on create (`auto_now_add=True`).
- `visitdatetime`, `duration` (positive int, minutes), optional `doctor` FK, optional `room` FK.
- `history = HistoricalRecords()`.

### Admission
- `patient` FK to `Patient` (CASCADE).
- Optional `doctor` FK (SET_NULL), optional `bed` FK (SET_NULL).
- `admission_date`, optional `discharge_date`.
- `reason` — `EncryptedTextField` (PHI).
- `notes` — `EncryptedTextField` (PHI), optional.
- `history = HistoricalRecords()`.

### ConsultationCode
- `code` (unique), `description`, `fixed_cost` (`DecimalField` max_digits=10, decimal_places=2).
- `history = HistoricalRecords()`.
- Ordered by `code`.

### Bill
- `patient` FK to `Patient` (CASCADE).
- Exactly one of `visit` or `admission` must be set — enforced by both `CheckConstraint` and `clean()`.
- `clean()` also validates that the linked visit/admission belongs to the selected patient.
- `consultation_code` FK to `ConsultationCode` (PROTECT).
- `additional_cost` (Decimal, default 0).
- `created_at` auto timestamp.
- `total_cost` — `@property` = `consultation_code.fixed_cost + additional_cost`.
- `history = HistoricalRecords()`.
- Ordered by `['-created_at', '-pk']`.

### MedicationPlan
- `patient` — `OneToOneField` to `Patient` (CASCADE), `related_name='medication_plan'`.
- `created_at` — auto timestamp.
- `history = HistoricalRecords()`.
- Created on demand by `MedicationPlanView` via `get_or_create`.

### MedicationEntry
- `plan` FK to `MedicationPlan` (CASCADE), `related_name='entries'`.
- `name` — `EncryptedTextField` (PHI).
- `quantity` — `EncryptedTextField` (PHI).
- `frequency` — `EncryptedTextField` (PHI).
- `extra_indications` — `EncryptedTextField` (PHI), optional.
- `history = HistoricalRecords()`.

### AuditLog
- Immutable HIPAA audit trail. Fields: `user` FK, `action`, `path`, `status_code`, `timestamp`.
- `action` choices: `GET`, `POST`, `PUT`, `PATCH`, `DELETE`.
- Has a composite index on `(user, -timestamp)` and a single index on `-timestamp`.
- Never add edit or delete behavior. Keep `AuditLogAdmin` read-only.

## Domain Rules

### Models

- `Patient.medicalhistory` and `Patient.dateofbirth` must remain encrypted fields.
- `Visit.details` must remain an encrypted field.
- `Admission.reason` and `Admission.notes` must remain encrypted fields.
- `MedicationEntry.name`, `.quantity`, `.frequency`, and `.extra_indications` must remain encrypted fields.
- Keep `HistoricalRecords()` on `Patient`, `Visit`, `Doctor`, `Room`, `Bed`, `Admission`, `ConsultationCode`, `Bill`, `MedicationPlan`, and `MedicationEntry`.
- Do not store patient age in the database; use `computed_age`.
- Keep `Doctor.specialization` constrained to the existing choices.
- Keep `Room.room_type` constrained to the existing choices.
- `Bed.room` must remain linked to ward rooms only (`limit_choices_to={'room_type': 'ward'}`).
- Keep current model relationships: `Visit` → `Patient` + optional `Doctor`/`Room`; `Admission` → `Patient` + optional `Doctor`/`Bed`; `Bill` → `Patient` + one of `Visit`/`Admission` + `ConsultationCode`; `MedicationEntry` → `MedicationPlan` → `Patient`.
- `AuditLog` is immutable. Never add behavior that allows editing or deleting audit records.

### Views

- Use class-based views.
- Keep `LoginRequiredMixin` on **all** views that access patient, visit, admission, billing, or medication data.
- `HomePageView`, `DeskView`, and `AboutPageView` are the only unauthenticated views.
- Prefer Django generic views (`CreateView`, `UpdateView`, `DeleteView`, `ListView`) for CRUD.
- Use `PatientDatalistMixin` (defined in `views.py`) on any view whose template needs a patient datalist for autocomplete.
- Use `SuccessMessageMixin` for create/edit views; set a `success_message`.
- `BillCreateView.get_initial()` pre-populates `patient`, `visit`, and `admission` from query params (`?patient=`, `?visit=`, `?admission=`).
- `BillListView` supports filtering by `?patient=`, `?visit=`, `?admission=`, and `?q=` (name or code search).
- `MedicationPlanView` uses `get_or_create` so a plan is auto-created on first access.
- `MedicationEntryCreateView` reads `?plan=` from GET params to pre-populate the plan FK.

### URL Naming

Named URL patterns (all in `registryform/urls.py`):

| Name | Pattern |
|---|---|
| `home` | `/` |
| `desk` | `/desk/` |
| `about` | `/about/` |
| `patient_new` | `/patient/new/` |
| `patient_list` | `/patients/` |
| `patient_edit` | `/patient/edit/<pk>/` |
| `patient_delete` | `/patient/delete/<pk>/` |
| `visit_new` | `/visit/new/` |
| `visit_list` | `/visits/` |
| `visit_edit` | `/visit/edit/<pk>/` |
| `visit_delete` | `/visit/delete/<pk>/` |
| `admission_new` | `/admission/new/` |
| `admission_list` | `/admissions/` |
| `admission_edit` | `/admission/edit/<pk>/` |
| `admission_delete` | `/admission/delete/<pk>/` |
| `bill_new` | `/bill/new/` |
| `bill_list` | `/bills/` |
| `bill_edit` | `/bill/edit/<pk>/` |
| `bill_delete` | `/bill/delete/<pk>/` |
| `medication_plan` | `/medication/plan/<patient_pk>/` |
| `medication_entry_new` | `/medication/entry/new/` |
| `medication_entry_edit` | `/medication/entry/edit/<pk>/` |
| `medication_entry_delete` | `/medication/entry/delete/<pk>/` |

Auth URLs are under `/accounts/` (namespaced `accounts:`):
`login`, `logout`, `register`, `password_reset`, `password_reset_done`, `password_reset_confirm`, `password_reset_complete`.

### Forms

- Use `ModelForm` subclasses.
- Keep Bootstrap `form-control` styling on form widgets.
- Keep the custom `PatientChoiceField` label behavior in visit-related forms.
- `MedicationEntryForm` must keep all four fields (`name`, `quantity`, `frequency`, `extra_indications`).

### Templates

- All templates must extend `base.html`.
- Use the vendored Bootstrap files already in `static/vendor/`.
- Include `{% csrf_token %}` in every POST form.
- Template naming: `list_<resource>.html`, `<resource>_form.html`, `confirm_delete.html` (shared).
- Templates live under `registryform/templates/registryform/`.
- Medication templates: `medication_plan.html`, `medication_entry_form.html`.

### Admin and History

- Register new domain models with `SimpleHistoryAdmin`.
- `BedAdmin` uses a `TabularInline` inside `RoomAdmin`.
- Keep `AuditLogAdmin` read-only (`has_add_permission`, `has_delete_permission`, `has_change_permission` all return `False`).

## Audit Logging Scope

`AuditLoggingMiddleware` (`registryform/middleware.py`) logs every authenticated request where `'patient'`, `'visit'`, or `'admission'` appears in the URL path. Current coverage:

| Path prefix | Logged |
|---|---|
| `/patient*/` | Yes |
| `/visit*/` | Yes |
| `/admission*/` | Yes |
| `/bills*/` | No (path contains neither keyword) |
| `/medication*/` | No |

When adding new sensitive endpoints, update the middleware path condition accordingly.

## Security Rules

These are non-negotiable:

1. Do not remove `AuditLoggingMiddleware` from `MIDDLEWARE` in settings.
2. Do not replace encrypted PHI fields with plain text fields.
3. Do not expose `SECRET_KEY` or `FIELD_ENCRYPTION_KEY` in code, tests, logs, or documentation.
4. Do not remove authentication requirements from patient, visit, admission, billing, or medication flows.
5. Do not allow deletion of `AuditLog` records through any interface.

## Authentication Notes

- `AUTH_USER_MODEL` must remain `accounts.CustomUser` (`AbstractUser` with unique `email`).
- Registration is token-gated: `RegistrationToken` (model in `accounts/`) must exist and be unused before a new user can register. Tokens are created by admins and marked `is_used=True` on successful registration.
- Login is session-based and supports username **or** email (handled by `CustomLoginForm`).
- Auth URLs are namespaced `accounts:` and live under `/accounts/`.
- `LOGIN_URL = '/accounts/login/'`, `LOGIN_REDIRECT_URL = '/desk/'`, `LOGOUT_REDIRECT_URL = '/accounts/login/'`.

## Internationalisation

- `LANGUAGE_CODE = 'en'`; supported languages: English (`en`) and Romanian (`ro`).
- Translation strings use `gettext_lazy as _` throughout models and forms.
- Translation files live in `cardiologydesk/locale/ro/`.

## Working Conventions

- Preserve the existing Django app structure and naming.
- Keep changes minimal and focused on the task.
- Match the existing style in models, views, forms, templates, and tests.
- If modifying models, views, or forms, update or add tests and run the Django test suite when feasible.
- When changing authentication behavior, add tests in `cardiologydesk/accounts/tests.py`.

## Testing

Run tests from `cardiologydesk/` with:

```bash
FIELD_ENCRYPTION_KEY=<key> python manage.py test
```

Or set the env var in the shell before running. The key must be a valid Fernet key; the dev default is in `settings.py` (never use it in production).

**registryform/tests.py** covers: patient age computation, patient/visit/admission/bill CRUD views, search filtering, success messages, redirects, form field rendering, model constraints, and billing totals (~14 test classes, 96+ test methods).

**accounts/tests.py** covers: `RegistrationToken` creation, token validation, form rejection for used/missing/mismatched tokens, email case-insensitivity (~2 test classes, 9 test methods).

Always run tests after changing models, views, or forms when the environment allows it.

## Deployment and Environment Notes

- **Production server**: gunicorn via `Procfile` (`cd cardiologydesk && gunicorn cardiologydesk.wsgi:application`).
- **Hosting**: Railway (`railway.toml`).
- **Static files**: served by `whitenoise` (configured in `MIDDLEWARE` and `STATICFILES_STORAGE`).
- **Database**: `dj-database-url` reads `DATABASE_URL` env var; falls back to SQLite in development.
- `FIELD_ENCRYPTION_KEY` must come from the environment (Fernet key, 32 url-safe base64 bytes).
- `SECRET_KEY` must not be hardcoded for production.
- Development uses SQLite; production uses PostgreSQL (`psycopg2-binary` installed).
