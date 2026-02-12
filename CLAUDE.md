# CLAUDE.md - Cardiology Desk

## Project Overview

Cardiology Desk is a Django 5.2 web application for managing patient visits and medical registry data. It is a HIPAA-focused healthcare application for medical professionals to manage patient records and visit documentation. The project uses Python 3.11, SQLite for storage, and Docker for containerized development.

## Repository Structure

```
cardiologydesk/                        # Django project root (contains manage.py)
├── cardiologydesk/                    # Project settings package
│   ├── settings.py                    # Django configuration
│   ├── urls.py                        # Root URL routing
│   ├── wsgi.py / asgi.py             # Server entry points
├── accounts/                          # Authentication app
│   ├── models.py                      # CustomUser (extends AbstractUser)
│   ├── views.py                       # Login, logout, register views
│   ├── forms.py                       # CustomLoginForm, CustomRegisterForm
│   ├── urls.py                        # Auth URL patterns
│   └── templates/accounts/            # Auth templates (login, register, password reset)
├── registryform/                      # Core domain app (patients & visits)
│   ├── models.py                      # Patient, Visit, AuditLog models
│   ├── views.py                       # CRUD views (all class-based)
│   ├── forms.py                       # PatientForm, VisitForm
│   ├── urls.py                        # App URL patterns
│   ├── middleware.py                  # AuditLoggingMiddleware (HIPAA)
│   ├── admin.py                       # Admin config with SimpleHistoryAdmin
│   └── templates/registryform/        # App templates (forms, lists)
├── static/
│   ├── css/site.css                   # Custom navbar CSS overrides
│   └── vendor/bootstrap/             # Bootstrap 5 (CSS + JS, bundled)
├── templates/
│   └── base.html                      # Root template (Bootstrap dark theme, navbar)
├── Dockerfile                         # Python 3.11-slim, non-root user
├── docker-compose.yml                 # Dev container (bind-mount, SQLite persist)
├── entrypoint.sh                      # Runs migrations, starts server
├── requirements.txt                   # Python dependencies
├── HIPAA_COMPLIANCE.md                # HIPAA compliance guidelines
└── readme.md                          # Docker quick-start
```

## Development Setup

### With Docker (recommended)

```bash
docker-compose up --build
```

This runs migrations automatically and starts the dev server on port 8000 with hot-reload (code is bind-mounted).

### Without Docker

```bash
cd cardiologydesk
pip install -r ../requirements.txt
python manage.py migrate --noinput
python manage.py runserver
```

The Django manage.py and all app directories are inside the `cardiologydesk/` subdirectory.

### Running Tests

```bash
cd cardiologydesk
python manage.py test
```

Tests use Django's default test runner with SQLite in-memory database. Note: test files exist (`accounts/tests.py`, `registryform/tests.py`) but have no test implementations yet.

### Running Migrations

```bash
cd cardiologydesk
python manage.py makemigrations
python manage.py migrate
```

## Architecture & Key Patterns

### Django Apps

- **`accounts`**: Authentication. Custom user model (`CustomUser` extending `AbstractUser`) with unique email. Views: `CustomLoginView`, `CustomLogoutView`, `CustomRegisterView`. Password reset flow is wired up.
- **`registryform`**: Core domain. Patient and Visit CRUD. AuditLog model for HIPAA compliance. All views require authentication via `LoginRequiredMixin`.

### Data Models

- **Patient**: `firstname`, `lastname`, `medicalhistory` (EncryptedTextField), `dateofbirth` (EncryptedDateField), `age` (EncryptedIntegerField). Has `HistoricalRecords()` for change tracking.
- **Visit**: `patientnumber` (ForeignKey to Patient), `details` (EncryptedTextField), `date` (auto-set DateField). Has `HistoricalRecords()`.
- **AuditLog**: Immutable audit trail — `user`, `action`, `path`, `status_code`, `timestamp`. Read-only in admin (no add/delete permissions).
- **CustomUser**: `username` (unique), `email` (unique). Set as `AUTH_USER_MODEL = 'accounts.CustomUser'` in settings.

### Views (all class-based)

| View | Type | URL Pattern |
|------|------|-------------|
| `DeskPageView` | TemplateView | `/` |
| `PatientCreateView` | CreateView | `/patient/new/` |
| `PatientEditView` | UpdateView | `/patient/edit/<int:pk>/` |
| `PatientListView` | ListView | `/patients/` |
| `VisitCreateView` | CreateView | `/visit/new/` |
| `VisitEditView` | UpdateView | `/visit/edit/<int:pk>/` |
| `VisitListView` | ListView | `/visits/` |

Auth views are under `/accounts/` (login, logout, register, password_reset).

### HIPAA Compliance Features

1. **Field-level encryption**: Sensitive patient data uses `django-encrypted-model-fields` (`EncryptedTextField`, `EncryptedDateField`, `EncryptedIntegerField`). Encryption key set via `FIELD_ENCRYPTION_KEY` env var.
2. **Audit logging**: `AuditLoggingMiddleware` in `registryform/middleware.py` logs all authenticated requests to patient/visit endpoints into `AuditLog`.
3. **Change tracking**: `django-simple-history` provides `HistoricalRecords()` on Patient and Visit models for full change history.
4. **Authentication**: All `registryform` views require login. See `HIPAA_COMPLIANCE.md` for full compliance roadmap.

## Key Dependencies

| Package | Purpose |
|---------|---------|
| Django 5.2.9 | Core web framework |
| django-encrypted-model-fields 0.6.5 | Field-level encryption for PHI data |
| django-simple-history 3.0.0 | Automatic model change tracking / audit trail |
| cryptography 46.0.4 | Encryption backend |

## Conventions & Rules

### Code Style

- **Class-based views only** — all views use Django CBVs (`CreateView`, `UpdateView`, `ListView`, `TemplateView`).
- **LoginRequiredMixin first** — must be the leftmost parent in view class inheritance: `class MyView(LoginRequiredMixin, CreateView)`.
- **Custom user model** — always use `AUTH_USER_MODEL` / `get_user_model()` instead of importing `User` directly.
- **Success URLs are hardcoded** — views use relative paths like `success_url = '/'` or `success_url = '/patients'`.

### Form Field Names vs Model Field Names

Form labels differ from model field names. When writing templates or referencing form fields, check `registryform/forms.py` and `accounts/forms.py` for the actual labels:
- `patientnumber` field renders as "Patient Nr."
- `dateofbirth` renders as "Date of Birth"
- `firstname` renders as "First Name"

### Templates

- Base template: `templates/base.html` — uses Bootstrap 5 dark theme (`data-bs-theme="dark"`)
- App templates follow Django convention: `<app>/templates/<app>/template_name.html`
- All POST forms must include `{% csrf_token %}`
- Static files reference local Bootstrap 5 from `static/vendor/bootstrap/`

### PHI & Security Rules

- **Never log PHI** — log user IDs and actions, never patient data content
- **Encrypt sensitive fields** — any new PHI field must use encrypted field types from `django-encrypted-model-fields`
- **AuditLog is immutable** — never add edit/delete capabilities for audit records
- **Never hardcode secrets** — use `os.environ.get()` for `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, and similar credentials
- See `HIPAA_COMPLIANCE.md` for detailed compliance requirements and checklists

### Database

- Development uses SQLite (`cardiologydesk.db`), persisted via Docker volume
- Migrations live in `<app>/migrations/`; always create migrations for model changes
- `DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'`

## Configuration

Key settings in `cardiologydesk/settings.py`:

```
AUTH_USER_MODEL = 'accounts.CustomUser'
LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/'
LOGOUT_REDIRECT_URL = '/accounts/login/'
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'  # dev only
```

Environment variables (used in settings):
- `DEBUG` — set to `1` for development, `0` for production
- `FIELD_ENCRYPTION_KEY` — Fernet key for field encryption (has dev fallback, must be set in production)
- `SECRET_KEY` — Django secret key (currently hardcoded, should use env var in production)

## Known Issues

- `registryform/tests.py` and `accounts/tests.py` are empty — no tests exist yet
- `list_visits.html` template is empty
- `list_patients.html` references fields not on the model (`patient.name`, `patient.gender`)
- `accounts/apps.py` contains a duplicate class definition
- Base template navbar references a `birth_list` URL that has no corresponding view/model
- `SECRET_KEY` and `FIELD_ENCRYPTION_KEY` are hardcoded in settings (dev only, must be env vars in production)
