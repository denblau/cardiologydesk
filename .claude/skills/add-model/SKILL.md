---
description: Add a complete new Django domain model to the registryform app — model class with encrypted PHI fields and HistoricalRecords, migration, admin registration, ModelForm, class-based views with LoginRequiredMixin, URL patterns, templates, and tests.
when_to_use: Use when asked to "add a model", "create a new entity", or "add [ModelName] to the system". Covers the full vertical slice from model to template. If the model already exists and only views are needed, use add-view instead.
allowed-tools: Bash, Read, Edit, Write
effort: high
---

# Add Domain Model

Add a new Django model to the `registryform` app following all project conventions.

## Steps

1. **Model** (`registryform/models.py`)
   - Add the model class with appropriate fields.
   - Include `history = HistoricalRecords()`.
   - Encrypt any PHI fields with `EncryptedTextField` / `EncryptedDateField` / `EncryptedIntegerField`.
   - Add `__str__` returning a human-readable label.
   - Add `class Meta` with `ordering` if useful.

2. **Migration**
   ```bash
   cd cardiologydesk && python manage.py makemigrations && python manage.py migrate
   ```

3. **Admin** (`registryform/admin.py`)
   - Register with `SimpleHistoryAdmin`.

4. **Form** (`registryform/forms.py`)
   - Add a `ModelForm` subclass.
   - Apply `form-control` Bootstrap class to all widgets via `attrs={'class': 'form-control'}`.

5. **Views** (`registryform/views.py`)
   - Add `LoginRequiredMixin` + `SuccessMessageMixin` `CreateView` and `UpdateView`.
   - Add `LoginRequiredMixin` `ListView` with search via `Q` if the list will be long.
   - Add `LoginRequiredMixin` `DeleteView` using `confirm_delete.html`.
   - Set `success_url` to the list URL.
   - Add `PatientDatalistMixin` if the form needs patient autocomplete.

6. **URLs** (`registryform/urls.py`)
   - Follow the naming pattern: `<resource>_new`, `<resource>_list`, `<resource>_edit`, `<resource>_delete`.
   - Use `path('<resource>/new/', ...)`, `path('<resource>s/', ...)`, `path('<resource>/edit/<int:pk>/', ...)`, `path('<resource>/delete/<int:pk>/', ...)`.

7. **Templates** (`registryform/templates/registryform/`)
   - `<resource>_form.html` — extend `base.html`, include `{% csrf_token %}`, Bootstrap `form-control` styling.
   - `list_<resource>s.html` — extend `base.html`, include search box, table of records.

8. **Tests** (`registryform/tests.py`)
   - Test unauthenticated access is redirected.
   - Test create, list, edit, delete with a logged-in user.

9. **Run tests**
   ```bash
   cd cardiologydesk && python manage.py test
   ```

## PHI checklist
- [ ] All fields containing patient health information use an encrypted field type.
- [ ] No PHI is exposed in `__str__`, logs, or template context variable names that bypass the normal rendering path.
- [ ] `AuditLoggingMiddleware` will automatically capture access — no extra wiring needed.
