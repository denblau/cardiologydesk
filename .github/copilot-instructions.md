# Cardiology Desk - AI Coding Agent Guide

## Architecture Overview

**Cardiology Desk** is a Django 5.2 web application for managing patient visits and medical registry data. It features two core Django apps:

- **`accounts`**: User authentication with custom user model (`CustomUser`) supporting email-based login and registration
- **`registryform`**: Core domain logic for patients and medical visits

The application uses class-based views (CBVs), Django's built-in auth system, and SQLite for storage. All views require `LoginRequiredMixin` authentication.

## Key Data Models

- **Patient** (`registryform/models.py`): Basic patient records with `firstname`, `lastname`, `dateofbirth`, `age`
- **Visit** (`registryform/models.py`): Medical visit records linked to Patient via ForeignKey, stores `details` and auto-captured `date`
- **CustomUser** (`accounts/models.py`): Extends Django's `AbstractUser` with unique email field for authentication

**Critical**: Forms in `registryform/forms.py` define field labels that differ from model names (e.g., `patientnumber` → "Patient Nr."). When creating templates, use form labels from the form classes, not model field names.

## URL Routing & Views

Root URL config: `cardiologydesk/urls.py`

**Main view classes** (`registryform/views.py`):
- `DeskPageView` (home)
- `PatientCreateView`, `PatientEditView`, `PatientListView`
- `VisitCreateView`, `VisitEditView`, `VisitListView`

**Auth views** (`accounts/views.py`):
- `CustomLoginView`, `CustomLogoutView`, `CustomRegisterView`

URL patterns use standard naming (e.g., `'desk'`, `'patient_new'`, `'patient_edit'`). All form views redirect to hardcoded URLs (e.g., `/` or `/patients`). Update success_url redirects when changing view locations.

## Development & Deployment

**Local Setup (Docker - Recommended)**:
```bash
docker-compose up --build
```
- Automatically runs migrations via `entrypoint.sh`
- SQLite database persisted to `./db.sqlite3` on host
- Code bind-mounted for hot-reload

**Without Docker**:
```bash
python manage.py migrate
python manage.py runserver
```

**Settings Context**:
- `DEBUG=True` for development (set `DEBUG=0` for production)
- `LOGIN_URL='/accounts/login/'`, `LOGIN_REDIRECT_URL='/'`
- Custom user model: `AUTH_USER_MODEL = 'accounts.CustomUser'`
- Installed apps include `registryform` and `accounts`

## Common Patterns & Conventions

1. **Authentication**: All `registryform` views use `LoginRequiredMixin`. Unauthenticated users redirect to `/accounts/login/`
2. **Form Handling**: Use `ModelForm` with `Meta.fields` to control exposed fields. Keep `PatientForm` and `VisitForm` field ordering in sync with templates
3. **CSRF Protection**: Enabled by default. Include `{% csrf_token %}` in all POST forms
4. **Template Location**: App templates live in `registryform/templates/registryform/`, auth templates in `accounts/templates/accounts/`
5. **Static Files**: Bootstrap vendor files in `static/vendor/bootstrap/` (already included for CSS/JS)

## CI/CD & Testing

No test files currently implemented. When adding tests, follow Django conventions: create `tests.py` in each app and use `python manage.py test`. The project uses Django's default test runner with SQLite in-memory database for tests.

## Important Conventions to Preserve

- Custom user model must remain in `accounts.models.CustomUser`
- All `registryform` views inherit `LoginRequiredMixin` before other base classes
- Success URLs must be relative paths (e.g., `'/'`, `'/patients'`)
- Form field names and model field names may differ; always check form definitions before writing templates
