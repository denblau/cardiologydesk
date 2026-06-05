# Claude Instructions for Cardiology Desk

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

## Model History

Every domain model (`Patient`, `Doctor`, `Room`, `Bed`, `Visit`, `Admission`, `ConsultationCode`, `Bill`, `MedicationPlan`, `MedicationEntry`) must keep `history = HistoricalRecords()`. Register new models with `SimpleHistoryAdmin`.

## Non-Obvious Domain Constraints

- **Patient age** must never be stored in the database. It is derived at runtime via the `computed_age` property.
- **Bill** requires exactly one of `visit` or `admission` (never both, never neither). This is enforced by both a `CheckConstraint` at the DB level and `clean()` at the form level — both are needed because `CheckConstraint` alone doesn't fire on form validation.
- **`Bill.clean()`** also cross-validates that the linked visit/admission belongs to the selected patient.
- **`Bed.room`** is limited to ward-type rooms via `limit_choices_to={'room_type': 'ward'}`. Don't relax this.
- **`MedicationPlanView`** uses `get_or_create` so a plan is auto-created on first access — there is intentionally no separate "create plan" flow.

## Audit Logging Scope Gap

`AuditLoggingMiddleware` logs authenticated requests where `'patient'`, `'visit'`, or `'admission'` appears in the URL path. `/bills/` and `/medication/` paths are **not** currently logged. When adding new sensitive endpoints, update the middleware path condition.

## Authentication Quirks

- `AUTH_USER_MODEL` is `accounts.CustomUser` — do not change this.
- Registration is **token-gated**: an admin must create a `RegistrationToken` before a new user can register. The token is marked `is_used=True` on successful registration.
- Login accepts username **or** email (handled by `CustomLoginForm`).

## View and Form Conventions

- Use class-based generic views (`CreateView`, `UpdateView`, `DeleteView`, `ListView`).
- Apply `PatientDatalistMixin` (defined in `views.py`) to any view whose template needs a patient autocomplete datalist.
- Apply `SuccessMessageMixin` to all create/edit views and set `success_message`.
- `BillCreateView` pre-populates `patient`, `visit`, and `admission` from `?patient=`, `?visit=`, `?admission=` query params — preserve this so billing links from other pages work.

## Testing

Run from `cardiologydesk/`:

```bash
FIELD_ENCRYPTION_KEY=<key> python manage.py test
```

The dev default key is in `settings.py` — never use it in production. Always run tests after changing models, views, or forms.

## Working Conventions

- Match existing style in models, views, forms, templates, and tests.
- Keep changes minimal and focused on the task.
- Templates extend `base.html`, use vendored Bootstrap from `static/vendor/`, and include `{% csrf_token %}` in every POST form.
- Auth URLs are namespaced `accounts:` and live under `/accounts/`.
- i18n: use `gettext_lazy as _` in models and forms; Romanian translations live in `cardiologydesk/locale/ro/`.
