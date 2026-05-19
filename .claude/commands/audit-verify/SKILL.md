---
description: Verify that AuditLoggingMiddleware is correctly wired in settings and that every patient, visit, and admission access is being recorded. Checks middleware presence, implementation correctness, and AuditLog admin read-only enforcement.
when_to_use: Use when asked to "verify audit logging", "check middleware", or after any change to middleware.py, settings.py MIDDLEWARE list, or AuditLog/AuditLogAdmin. Also use if audit log entries seem missing or incorrect.
allowed-tools: Bash, Read
---

# Verify Audit Logging

Confirm that the audit logging middleware is wired correctly and that patient/visit/admission access is being recorded.

## Automated checks

1. **Middleware is present**
   ```bash
   grep -n "AuditLoggingMiddleware" cardiologydesk/cardiologydesk/settings.py
   ```
   Expected: one line with `'registryform.middleware.AuditLoggingMiddleware'` inside `MIDDLEWARE`.

2. **Middleware implementation**
   ```bash
   cat cardiologydesk/registryform/middleware.py
   ```
   Confirm it writes to `AuditLog` on every response for relevant paths, and handles exceptions without swallowing them.

3. **AuditLog admin is read-only**
   ```bash
   grep -A 10 "AuditLogAdmin" cardiologydesk/registryform/admin.py
   ```
   Confirm `has_add_permission`, `has_change_permission`, and `has_delete_permission` all return `False`.

4. **No delete view for AuditLog**
   ```bash
   grep -rn "AuditLog" cardiologydesk/registryform/views.py cardiologydesk/registryform/urls.py
   ```
   Expected: no results (AuditLog is not exposed in user-facing views).

## Manual smoke test (dev server)

1. Start the dev server and log in.
2. Create or view a patient record.
3. In the Django admin, open `Audit Logs` and confirm a new entry was created for your action.
4. Confirm the admin shows no Add, Change, or Delete buttons for `AuditLog`.
