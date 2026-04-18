# GitHub Copilot Instructions for Cardiology Desk

## Project Overview

Cardiology Desk is a HIPAA-aware Django patient registry application. It is a traditional server-rendered app using Django templates and Bootstrap 5. There is no REST API and no JavaScript framework.

Key requirements:
- Sensitive patient data must remain encrypted at the field level.
- Every authenticated request touching patient, visit, or admission resources must remain audit logged.
- Model change history must remain enabled.
- Patient, visit, and admission views must remain authenticated.

## Repository Structure

- `cardiologydesk/registryform/`: core domain app for patients, visits, audit logging, forms, views, templates, and tests.
- `cardiologydesk/accounts/`: authentication app with custom user model, login by username or email, registration, and password reset flow.
- `cardiologydesk/cardiologydesk/`: Django settings and root URL configuration.
- `cardiologydesk/static/`: vendored Bootstrap assets and site CSS.

## Technology Stack

- Django 5.2.9
- Python 3.11
- SQLite for development
- Django templates plus Bootstrap 5
- `django-encrypted-model-fields`
- `django-simple-history`

## Domain Rules

### Models

- `Patient.medicalhistory` and `Patient.dateofbirth` must remain encrypted fields.
- `Visit.details` must remain an encrypted field.
- `Admission.reason` and `Admission.notes` must remain encrypted fields.
- Keep `HistoricalRecords()` on `Patient`, `Visit`, `Doctor`, `Room`, `Bed`, and `Admission`.
- Do not store patient age in the database; use the computed property.
- Keep `Doctor.specialization` constrained to the existing specialization choices.
- Keep `Room.room_type` constrained to the existing room type choices.
- `Bed.room` must remain linked to ward rooms only (`limit_choices_to={'room_type': 'ward'}`).
- Keep current model relationships: `Visit` links to `Patient` and optional `Doctor`/`Room`; `Admission` links to `Patient`, optional `Doctor`, and optional `Bed`.
- `AuditLog` is immutable. Never add behavior that allows editing or deleting audit records.

### Views

- Use class-based views.
- Keep `LoginRequiredMixin` on all views that access patient, visit, or admission data.
- Prefer Django generic views for CRUD.

### Forms

- Use `ModelForm` subclasses.
- Keep Bootstrap `form-control` styling on form widgets.
- Keep the custom patient choice label behavior in visit-related forms.

### Templates

- All templates should extend `base.html`.
- Use the vendored Bootstrap files already in the repository.
- Include `{% csrf_token %}` in every POST form.
- Follow the existing template naming patterns.

### Admin and History

- Register new domain models with `SimpleHistoryAdmin` when appropriate.
- Keep `AuditLogAdmin` read-only.

## Security Rules

These are non-negotiable:

1. Do not remove `AuditLoggingMiddleware` from settings.
2. Do not replace encrypted PHI fields with plain text fields.
3. Do not expose `SECRET_KEY` or `FIELD_ENCRYPTION_KEY` in code, tests, logs, or documentation.
4. Do not remove authentication requirements from patient, visit, or admission flows.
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
- The project supports Docker via `docker-compose.yml` and `entrypoint.sh`.
- Development uses SQLite, but production hardening should preserve the current security model.
