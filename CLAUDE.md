# CLAUDE.md — Cardiology Desk

AI assistant guide for the Cardiology Desk Django application. Read this before making any changes.

---

## Project Overview

Cardiology Desk is a HIPAA-aware patient registry web application built with Django. It allows authenticated clinicians to register patients, record visit details, and maintain an auditable history of all data access and changes.

**Key characteristics:**
- All sensitive patient data (DOB, medical history, visit details) is encrypted at the field level
- Every authenticated request to patient/visit resources is logged to an immutable audit trail
- Change history is tracked on all models
- Traditional server-rendered Django app (no REST API, no JavaScript framework)

---

## Repository Structure

```
cardiologydesk/                  # Root (Docker/deployment files)
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
├── requirements.txt
├── readme.md
├── HIPAA_COMPLIANCE.md          # Detailed HIPAA implementation guide
├── .github/
│   └── copilot-instructions.md  # AI agent coding guide
└── cardiologydesk/              # Django project root
    ├── manage.py
    ├── cardiologydesk.db        # SQLite database (dev only)
    ├── cardiologydesk/          # Django project config package
    │   ├── settings.py
    │   ├── urls.py              # Root URL router
    │   ├── wsgi.py
    │   └── asgi.py
    ├── registryform/            # Core domain app (patients & visits)
    │   ├── models.py
    │   ├── views.py
    │   ├── forms.py
    │   ├── urls.py
    │   ├── admin.py
    │   ├── middleware.py        # HIPAA audit logging middleware
    │   ├── tests.py
    │   ├── migrations/
    │   └── templates/
    │       ├── base.html        # Shared base with Bootstrap navbar
    │       └── registryform/    # App-specific templates
    ├── accounts/                # Authentication app
    │   ├── models.py            # CustomUser (extends AbstractUser)
    │   ├── views.py             # Login, Logout, Register views
    │   ├── forms.py
    │   ├── urls.py
    │   ├── migrations/
    │   └── templates/accounts/  # 7 auth templates (login, register, password reset)
    └── static/
        ├── css/site.css         # Custom navbar styling
        └── vendor/bootstrap/    # Bootstrap 5 (full vendor copy)
```

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Framework | Django 5.2.9 |
| Runtime | Python 3.11 |
| Database | SQLite (dev) |
| Frontend | Django templates + Bootstrap 5 |
| Field encryption | `django-encrypted-model-fields` 0.6.5 |
| Change history | `django-simple-history` 3.0.0 |
| Crypto primitives | `cryptography` 46.0.4 |
| Container | Docker (python:3.11-slim) |

---

## Django Apps

### `registryform` — Core domain

**Models** (`registryform/models.py`):
- **`Patient`**: firstname, lastname, medicalhistory *(encrypted)*, dateofbirth *(encrypted)*, registration_date *(auto-set on creation)*, `computed_age` property
- **`Doctor`**: firstname, lastname, specialization (choices: `General`, `Cardiologist`)
- **`Visit`**: patientnumber (FK → Patient), details *(encrypted)*, creationdate *(auto-set on creation)*, visitdatetime, duration *(minutes, optional)*, doctor (FK → Doctor, optional)
- **`AuditLog`**: user (FK), action (GET/POST/PUT/DELETE/PATCH), path, status_code, timestamp, indexed by timestamp and (user, timestamp) — **immutable, never edit or delete**

All `Patient` and `Visit` fields use `HistoricalRecords()` for automatic change tracking.

**Views** (`registryform/views.py`):
All domain views require authentication via `LoginRequiredMixin`.

| View | Type | URL |
|------|------|-----|
| HomePageView | TemplateView | `/` |
| DeskView | TemplateView | `/desk/` |
| AboutPageView | TemplateView | `/about/` |
| PatientCreateView | CreateView | `/patient/new/` |
| PatientEditView | UpdateView | `/patient/edit/<pk>/` |
| PatientDeleteView | DeleteView | `/patient/delete/<pk>/` |
| PatientListView | ListView | `/patients/` |
| VisitCreateView | CreateView | `/visit/new/` |
| VisitEditView | UpdateView | `/visit/edit/<pk>/` |
| VisitDeleteView | DeleteView | `/visit/delete/<pk>/` |
| VisitListView | ListView | `/visits/` |

**Forms** (`registryform/forms.py`):
- `PatientForm`: Fields — firstname, lastname, medicalhistory, dateofbirth; all widgets use Bootstrap `form-control`
- `VisitForm`: Fields — patientnumber (custom `PatientChoiceField`, label `Patient Nr.`), visitdatetime, duration, details, doctor

`VisitForm` uses custom widgets (`datetime-local`, numeric duration input, textarea/select controls) and orders patient options by lastname, firstname, pk.

**Middleware** (`registryform/middleware.py`):
`AuditLoggingMiddleware` logs every authenticated request where the path contains `patient` or `visit` into `AuditLog` (including method, path, status code, and timestamp). Do not remove or bypass this middleware.

### `accounts` — Authentication

- **`CustomUser`**: extends `AbstractUser`, adds unique `email` field
- **`CustomLoginForm`**: supports login by username **or** email (email input resolves user, then authenticates by username)
- **`CustomPasswordResetForm`**: password-reset request form with Bootstrap styling
- **`CustomSetPasswordForm`**: password-reset confirmation form with Bootstrap styling
- Provides: login, logout, register, and full password-reset email flow

**Auth URLs** (prefixed at `/accounts/`, namespace `accounts:`):
- `login/` — `CustomLoginView`
- `logout/` — `CustomLogoutView`
- `register/` — `CustomRegisterView`
- `password_reset/` — Django `PasswordResetView` with `CustomPasswordResetForm`
- `password_reset/done/` — Django `PasswordResetDoneView`
- `reset/<uidb64>/<token>/` — Django `PasswordResetConfirmView` with `CustomSetPasswordForm`
- `reset/done/` — Django `PasswordResetCompleteView`

---

## Data & Security Model

### Encrypted Fields
These fields are encrypted at rest using `django-encrypted-model-fields`:
- `Patient.medicalhistory` — `EncryptedTextField`
- `Patient.dateofbirth` — `EncryptedDateField`
- `Visit.details` — `EncryptedTextField`

The encryption key is set via the `FIELD_ENCRYPTION_KEY` environment variable. Never hardcode this key.

### Audit Logging
Every authenticated HTTP request touching patient or visit resources is stored in `AuditLog`. The admin prevents any add or delete operations on this model. Never remove the `AuditLoggingMiddleware` from settings.

### Change History
`django-simple-history` creates shadow `Historical*` tables for `Patient` and `Visit`. The Django admin shows this history via `SimpleHistoryAdmin`. Do not remove `HistoricalRecords()` from models.

### Authentication
- `LOGIN_URL = '/accounts/login/'`
- `LOGIN_REDIRECT_URL = '/desk/'`
- `LOGOUT_REDIRECT_URL = '/accounts/login/'`
- Session-based auth (no JWT/tokens)

---

## Development Setup

### Docker (recommended)

```bash
# Build and start
docker-compose up --build

# App runs at http://localhost:8000
```

The entrypoint script runs migrations automatically on startup.

### Manual Setup

```bash
cd cardiologydesk
pip install -r requirements.txt

export FIELD_ENCRYPTION_KEY=<your-key>   # or use dev default
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `FIELD_ENCRYPTION_KEY` | Production | 32-byte base64-encoded encryption key for PHI fields |
| `DEBUG` | No | Set to `0` to disable debug mode (use gunicorn) |
| `SECRET_KEY` | Production | Replace the hardcoded dev key in settings.py |

---

## Running Tests

```bash
cd cardiologydesk
python manage.py test
```

Tests are in `registryform/tests.py`:
- `PatientComputedAgeTest` — age calculation logic (with/without DOB, birthday edge cases)
- `PatientListViewTest` — list view rendering, login requirement enforcement
- `VisitFormTest` — patient dropdown labels and visit create template rendering checks
- `SaveRedirectAndMessageTest` — create/edit/delete redirect and success-message behavior for Patient and Visit

The `accounts/tests.py` file exists but is empty — add tests there when modifying auth logic.

Always run tests after making changes to models, views, or forms.

---

## Code Conventions

### Views
- Use **Class-Based Views** (CBVs) — do not add function-based views
- Always apply `LoginRequiredMixin` to any view that accesses patient or visit data
- Use `CreateView`, `UpdateView`, `DeleteView`, `ListView` for CRUD; override `get_queryset` or `form_valid` when needed

### Models
- Keep encrypted fields encrypted — never swap to plain `CharField`/`TextField` for PHI data
- Always include `HistoricalRecords()` on new domain models
- The `Patient.computed_age` property calculates age from `dateofbirth` at runtime — do not store age as a field

### Forms
- Use `ModelForm` subclasses
- Apply `form-control` Bootstrap class to all widget inputs
- Override field labels in the `Meta.labels` dict rather than the model
- Keep custom choice label behavior in `PatientChoiceField` for patient selection UX

### Templates
- All templates extend `base.html`
- Use Bootstrap 5 classes from the vendored copy at `static/vendor/bootstrap/`
- CSRF token (`{% csrf_token %}`) is mandatory in all POST forms
- Template names follow `<app>/<model>_<action>.html` pattern

### URLs
- Patient/visit CRUD: use `<pk>` for edit and delete URLs
- Auth URLs are namespaced under `/accounts/`
- Name all URL patterns for use with `{% url %}` in templates

### Admin
- Register new domain models with `SimpleHistoryAdmin` to expose change history
- `AuditLogAdmin` must remain read-only — do not grant add/change/delete permissions

### Security Rules (Non-Negotiable)
1. Never remove `AuditLoggingMiddleware` from `MIDDLEWARE` in settings
2. Never store PHI (dates of birth, medical records, visit notes) in unencrypted fields
3. Never expose `SECRET_KEY` or `FIELD_ENCRYPTION_KEY` in source code or logs
4. Always keep `LoginRequiredMixin` on patient/visit views
5. Do not allow deletion of `AuditLog` records through any interface

---

## Settings Notes

- `AUTH_USER_MODEL = 'accounts.CustomUser'` — set from the start; do not change
- Database uses SQLite file `cardiologydesk.db` in `cardiologydesk/`
- `EMAIL_BACKEND` is set to console backend for development (prints emails to stdout)
- Static files are served via `STATICFILES_DIRS` pointing to `static/`; run `collectstatic` for production
- `SIMPLE_HISTORY_REVERT_DISABLED = False` — history revert is available in admin

---

## Deployment Notes

The `entrypoint.sh` supports two modes:
- **Development** (`DEBUG=1`): `python manage.py runserver 0.0.0.0:8000`
- **Production** (`DEBUG=0`): gunicorn with 3 workers (add `gunicorn` to `requirements.txt`)

For production, also:
- Set `ALLOWED_HOSTS` to your domain
- Configure a proper database (PostgreSQL recommended)
- Set `FIELD_ENCRYPTION_KEY` from a secrets manager
- Rotate `SECRET_KEY`
- Enable HTTPS / set `SECURE_SSL_REDIRECT = True`

See `HIPAA_COMPLIANCE.md` for the full compliance checklist and production hardening steps.

---

## Key Files Quick Reference

| Purpose | File |
|---------|------|
| Domain models | `cardiologydesk/registryform/models.py` |
| Domain views | `cardiologydesk/registryform/views.py` |
| Domain forms | `cardiologydesk/registryform/forms.py` |
| Audit middleware | `cardiologydesk/registryform/middleware.py` |
| URL routing | `cardiologydesk/cardiologydesk/urls.py` |
| Django settings | `cardiologydesk/cardiologydesk/settings.py` |
| Auth models | `cardiologydesk/accounts/models.py` |
| Base template | `cardiologydesk/registryform/templates/base.html` |
| Tests | `cardiologydesk/registryform/tests.py` |
| HIPAA guide | `HIPAA_COMPLIANCE.md` |
