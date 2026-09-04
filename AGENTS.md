# Agent Instructions for Cardiology Desk

## What This App Is

A HIPAA-aware Django patient registry. Server-rendered templates only — no REST API, no JS framework. Deployed on Railway with PostgreSQL; SQLite in development.

## Non-Negotiable Security Rules

1. Never remove `AuditLoggingMiddleware` from `MIDDLEWARE` in `settings.py`.
2. Never replace encrypted PHI fields (`EncryptedTextField`, `EncryptedDateField`) with plain text fields.
3. Never expose `SECRET_KEY` or `FIELD_ENCRYPTION_KEY` in code, tests, logs, or documentation.
4. Never remove `LoginRequiredMixin` from any view that touches patient, visit, admission, billing, or medication data. The only unauthenticated views are `HomePageView`, `DeskView`, and `AboutPageView`.
5. Never allow `AuditLog` records to be edited or deleted through any interface. `AuditLogAdmin` must remain fully read-only.

## PHI Encryption

The following fields must remain encrypted (`django-encrypted-model-fields`):

- `Patient`: `medicalhistory`, `dateofbirth`
- `Visit`: `details`
- `Admission`: `reason`, `notes`
- `MedicationEntry`: `name`, `quantity`, `frequency`, `extra_indications`

## Model Schema Reference

`docs/schema.md` contains the authoritative Mermaid ER diagram for all models and their relationships. Read it when you need to understand model structure or relationships before writing queries, views, or forms.

**Keep `docs/schema.md` in sync with every model change.** After adding, removing, or modifying any model or field in `registryform/models.py` or `accounts/models.py`, update the ER diagram and the Notes section in `docs/schema.md` to reflect the new state before considering the task complete.

## Model History

Every domain model (`Patient`, `Doctor`, `Room`, `Bed`, `Visit`, `Admission`, `ConsultationCode`, `Bill`, `MedicationPlan`, `MedicationEntry`, `ClinicalMeasurement`) must keep `history = HistoricalRecords()`. Register new models with `SimpleHistoryAdmin`.

## Non-Obvious Domain Constraints

- **Patient age** must never be stored in the database. It is derived at runtime via the `computed_age` property.
- **Bill** requires exactly one of `visit` or `admission` (never both, never neither). This is enforced by both a `CheckConstraint` at the DB level and `clean()` at the form level — both are needed because `CheckConstraint` alone doesn't fire on form validation.
- **`Bill.clean()`** also cross-validates that the linked visit/admission belongs to the selected patient.
- **`Bed.room`** is limited to ward-type rooms via `limit_choices_to={'room_type': 'ward'}`. Don't relax this.
- **`MedicationPlanView`** uses `get_or_create` so a plan is auto-created on first access — there is intentionally no separate "create plan" flow.

> **Note:**
> `AuditLoggingMiddleware` logs authenticated requests where `'patient'`, `'visit'`, `'admission'`, or `'measurement'` appears in the URL path. `/bills/` and `/medication/` paths are **not** currently logged. When adding new sensitive endpoints, update the middleware path condition.

## Authentication Quirks

- `AUTH_USER_MODEL` is `accounts.CustomUser` — do not change this.
- Registration is **token-gated**: an admin must create a `RegistrationToken` before a new user can register. The token is marked `is_used=True` on successful registration.
- Login accepts username **or** email (handled by `CustomLoginForm`).

## View and Form Conventions

- Use class-based generic views (`CreateView`, `UpdateView`, `DeleteView`, `ListView`).
- Apply `PatientDatalistMixin` (defined in `views.py`) to any view whose template needs a patient autocomplete datalist.
- Apply `SuccessMessageMixin` to all create/edit views and set `success_message`.
- `BillCreateView` pre-populates `patient`, `visit`, and `admission` from `?patient=`, `?visit=`, `?admission=` query params — preserve this so billing links from other pages work.
- `ClinicalMeasurement` views (`ListView`, `CreateView`, `EditView`, `DeleteView`) follow the same CBV patterns with `LoginRequiredMixin` and `SuccessMessageMixin`. The list view is nested at `/patient/<pk>/measurements/`. The create view accepts `?patient=` query param pre-population.

## Django Commands

All commands run from `cardiologydesk/` (the inner directory containing `manage.py`).

`FIELD_ENCRYPTION_KEY` is only required when `DEBUG=0`. In development (`DEBUG=1`, the default) a hardcoded fallback key in `settings.py` is used automatically — never use that key in production.

### Tests

```bash
python manage.py test
```

Run a single app or test class:

```bash
python manage.py test registryform
python manage.py test registryform.tests.PatientViewTests
```

Always run tests after changing models, views, or forms.

### Migrations

After any model change:

```bash
python manage.py makemigrations
python manage.py migrate
```

Check for unapplied migrations without running them:

```bash
python manage.py migrate --check
```

### Development Server

```bash
python manage.py runserver
```

### Seed Test Data

Generate realistic cardiology test data (patients, doctors, rooms, beds, visits, admissions, measurements, medication, billing, and login accounts) for development and manual testing:

```bash
python manage.py seed_data
```

Optionally clear existing clinical test data before re-seeding:

```bash
python manage.py seed_data --clear
```

### Django Shell

Useful for inspecting encrypted field values, testing queries, or verifying model behaviour:

```bash
python manage.py shell
```

### Create Superuser

```bash
python manage.py createsuperuser
```

### Translations

After adding or changing translatable strings:

```bash
python manage.py makemessages -l ro   # extract strings into .po file
python manage.py compilemessages      # compile .po → .mo
```

Translation files live in `cardiologydesk/locale/ro/`.

## Working Conventions

- Match existing style in models, views, forms, templates, and tests.
- Keep changes minimal and focused on the task.
- Templates extend `base.html`, use vendored Bootstrap from `static/vendor/`, and include `{% csrf_token %}` in every POST form.
- Auth URLs are namespaced `accounts:` and live under `/accounts/`.
- i18n: use `gettext_lazy as _` in models and forms; Romanian translations live in `cardiologydesk/locale/ro/`.
