---
description: HIPAA compliance check for cardiologydesk. Verifies that PHI fields are encrypted, audit logging is active, all PHI views require authentication, and secrets are not hardcoded. Run before committing any change that touches models, views, settings, or middleware.
when_to_use: Use when asked to "check HIPAA", "compliance review", "security review", or before any PR that modifies Patient, Visit, Admission fields, authentication, or middleware. Also use when a new field might contain patient health information.
allowed-tools: Bash, Read
---

# HIPAA Compliance Check

Review the current changes (or the named file/area) for HIPAA compliance against the project's security rules.

## Checklist

### Encrypted PHI fields
- [ ] `Patient.medicalhistory` is `EncryptedTextField`.
- [ ] `Patient.dateofbirth` is `EncryptedDateField`.
- [ ] `Visit.details` is `EncryptedTextField`.
- [ ] `Admission.reason` is `EncryptedTextField`.
- [ ] `Admission.notes` is `EncryptedTextField`.
- [ ] Any new field containing health information uses an encrypted field type.

### Audit logging
- [ ] `AuditLoggingMiddleware` is present in `MIDDLEWARE` in `settings.py`.
- [ ] No view that accesses patient/visit/admission data bypasses the middleware (e.g., via `@csrf_exempt` with no session check).
- [ ] `AuditLog` has no delete or edit path in admin, views, or management commands.

### Authentication
- [ ] Every view touching patient, visit, admission, or billing data has `LoginRequiredMixin`.
- [ ] No URL pattern exposes PHI without authentication.
- [ ] `AUTH_USER_MODEL = 'accounts.CustomUser'` is unchanged.

### Secrets
- [ ] `SECRET_KEY` is not hardcoded.
- [ ] `FIELD_ENCRYPTION_KEY` is read from the environment, not committed.
- [ ] No test file prints or logs key material.

### Change history
- [ ] All PHI-bearing models keep `history = HistoricalRecords()`.

## How to run

Read the diff with `git diff` (or `git diff HEAD~1`) and work through each checklist item above. Report any item that is violated or cannot be confirmed.
