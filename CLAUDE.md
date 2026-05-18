# Claude Instructions for Cardiology Desk

## Project Overview

Cardiology Desk is a HIPAA-aware Django patient registry application. It is a traditional server-rendered app using Django templates and Bootstrap 5. There is no REST API and no JavaScript framework.

Key requirements:
- Sensitive patient data must remain encrypted at the field level.
- Every authenticated request touching patient, visit, or admission resources must remain audit logged.
- Model change history must remain enabled.
- Patient, visit, admission, and billing views must remain authenticated.

## Repository Structure

- `cardiologydesk/registryform/`: core domain app — models, forms, views, URLs, templates, middleware, admin, and tests.
- `cardiologydesk/registryform/templates/`: Django templates; `base.html` at the root, per-app templates under `registryform/`.
- `cardiologydesk/accounts/`: authentication app with custom user model, login by username or email, registration, and password reset flow.
- `cardiologydesk/cardiologydesk/`: Django settings and root URL configuration.
- `cardiologydesk/static/`: vendored Bootstrap assets and site CSS.
- `docs/schema.md`: domain schema reference.
- `HIPAA_COMPLIANCE.md`: compliance notes.

## Technology Stack

- Django 5.2.9
- Python 3.11
- SQLite for development
- Django templates plus Bootstrap 5
- `django-encrypted-model-fields`
- `django-simple-history`

## Domain Models

### Patient
- `firstname`, `lastname` — plain `CharField`.
- `medicalhistory` — `EncryptedTextField` (PHI).
- `dateofbirth` — `EncryptedDateField` (PHI).
- `registration_date` — auto timestamp.
- `computed_age` — `@property`, derived from `dateofbirth`; never stored.
- `history = HistoricalRecords()`.

### Doctor
- `firstname`, `lastname`, `specialization`.
- `specialization` choices: `'General'`, `'Cardiologist'`. No others.
- `history = HistoricalRecords()`.

### Room
- `name`, `location`, `room_type`.
- `room_type` choices: `'examination'`, `'ward'`. No others.
- `history = HistoricalRecords()`.

### Bed
- `label`, `room` FK to `Room` (ward rooms only via `limit_choices_to={'room_type': 'ward'}`).
- `history = HistoricalRecords()`.

### Visit
- `patientnumber` FK to `Patient` (CASCADE).
- `details` — `EncryptedTextField` (PHI).
- `creationdate` — auto on create.
- `visitdatetime`, `duration` (minutes), optional `doctor` FK, optional `room` FK.
- `history = HistoricalRecords()`.

### Admission
- `patient` FK to `Patient` (CASCADE).
- Optional `doctor` FK, optional `bed` FK.
- `admission_date`, optional `discharge_date`.
- `reason` — `EncryptedTextField` (PHI).
- `notes` — `EncryptedTextField` (PHI), optional.
- `history = HistoricalRecords()`.

### ConsultationCode
- `code` (unique), `description`, `fixed_cost` (DecimalField).
- `history = HistoricalRecords()`.
- Ordered by `code`.

### Bill
- `patient` FK to `Patient` (CASCADE).
- Exactly one of `visit` or `admission` must be set (enforced by `CheckConstraint` and `clean()`).
- `consultation_code` FK to `ConsultationCode` (PROTECT).
- `additional_cost` (Decimal, default 0).
- `created_at` auto timestamp.
- `total_cost` — `@property` = `consultation_code.fixed_cost + additional_cost`.
- `history = HistoricalRecords()`.
- Ordered by `['-created_at', '-pk']`.

### AuditLog
- Immutable HIPAA audit trail. Fields: `user`, `action`, `path`, `status_code`, `timestamp`.
- `action` choices: `GET`, `POST`, `PUT`, `PATCH`, `DELETE`.
- Never add edit or delete behavior. Keep `AuditLogAdmin` read-only.

## Domain Rules

### Models

- `Patient.medicalhistory` and `Patient.dateofbirth` must remain encrypted fields.
- `Visit.details` must remain an encrypted field.
- `Admission.reason` and `Admission.notes` must remain encrypted fields.
- Keep `HistoricalRecords()` on `Patient`, `Visit`, `Doctor`, `Room`, `Bed`, `Admission`, `ConsultationCode`, and `Bill`.
- Do not store patient age in the database; use the computed property.
- Keep `Doctor.specialization` constrained to the existing specialization choices.
- Keep `Room.room_type` constrained to the existing room type choices.
- `Bed.room` must remain linked to ward rooms only (`limit_choices_to={'room_type': 'ward'}`).
- Keep current model relationships: `Visit` links to `Patient` and optional `Doctor`/`Room`; `Admission` links to `Patient`, optional `Doctor`, and optional `Bed`; `Bill` links to `Patient`, one of `Visit`/`Admission`, and a `ConsultationCode`.
- `AuditLog` is immutable. Never add behavior that allows editing or deleting audit records.

### Views

- Use class-based views.
- Keep `LoginRequiredMixin` on **all** views that access patient, visit, admission, or billing data.
- `HomePageView`, `DeskView`, and `AboutPageView` are the only unauthenticated views.
- Prefer Django generic views (`CreateView`, `UpdateView`, `DeleteView`, `ListView`) for CRUD.
- Use `PatientDatalistMixin` (defined in `views.py`) on any view whose template needs a patient datalist for autocomplete.
- Use `SuccessMessageMixin` for create/edit views; set a `success_message`.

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

### Forms

- Use `ModelForm` subclasses.
- Keep Bootstrap `form-control` styling on form widgets.
- Keep the custom patient choice label behavior in visit-related forms.

### Templates

- All templates must extend `base.html`.
- Use the vendored Bootstrap files already in the repository.
- Include `{% csrf_token %}` in every POST form.
- Template naming: `list_<resource>.html`, `<resource>_form.html`, `confirm_delete.html` (shared).
- Templates live under `registryform/templates/registryform/`.

### Admin and History

- Register new domain models with `SimpleHistoryAdmin` when appropriate.
- Keep `AuditLogAdmin` read-only.

## Security Rules

These are non-negotiable:

1. Do not remove `AuditLoggingMiddleware` from settings.
2. Do not replace encrypted PHI fields with plain text fields.
3. Do not expose `SECRET_KEY` or `FIELD_ENCRYPTION_KEY` in code, tests, logs, or documentation.
4. Do not remove authentication requirements from patient, visit, admission, or billing flows.
5. Do not allow deletion of `AuditLog` records through any interface.

## Authentication Notes

- `AUTH_USER_MODEL` must remain `accounts.CustomUser`.
- Login is session-based.
- Auth URLs are under `/accounts/`.
- Login supports username or email.

## Working Conventions

- Preserve the existing Django app structure and naming.
- Keep changes minimal and focused on the task.
- Match the existing style in models, views, forms, templates, and tests.
- If modifying models, views, or forms, update or add tests and run the Django test suite when feasible.
- When changing authentication behavior, add tests in `cardiologydesk/accounts/tests.py`.

## Testing

Run tests from `cardiologydesk/` with:

```bash
python manage.py test
```

Always run tests after changing models, views, or forms when the environment allows it.

## Deployment and Environment Notes

- `FIELD_ENCRYPTION_KEY` must come from the environment.
- `SECRET_KEY` must not be hardcoded for production.
- Development uses SQLite, but production hardening should preserve the current security model.
