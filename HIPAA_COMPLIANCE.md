# HIPAA Compliance Guide - Cardiology Desk

## Overview

This document outlines HIPAA (Health Insurance Portability and Accountability Act) compliance requirements and implementation strategies for the Cardiology Desk Django application. HIPAA protects patient privacy and security of Protected Health Information (PHI).

**Last Updated**: December 7, 2026

---

## Table of Contents

1. [HIPAA Requirements](#hipaa-requirements)
2. [Required Controls](#required-controls)
3. [Implementation Checklist](#implementation-checklist)
4. [Security Best Practices](#security-best-practices)
5. [Data Handling Guidelines](#data-handling-guidelines)

---

## HIPAA Requirements

### The Privacy Rule
- Protects the privacy of PHI
- Sets standards for when and how health information can be used and disclosed
- Gives patients rights to access, amend, and receive accounting of disclosures

### The Security Rule
- Requires administrative, physical, and technical safeguards
- Mandates encryption of PHI in transit and at rest
- Requires audit controls and access management

### The Breach Notification Rule
- Entities must notify individuals when their PHI is breached
- Requires notification to affected individuals, HHS, and media (if >500 individuals affected)

---

## Required Controls

### Administrative Controls

#### 1. **Access Control Policy**
- [ ] Implement role-based access control (RBAC)
- [ ] Define user roles: Admin, Doctor, Nurse, Receptionist
- [ ] Grant minimum necessary permissions per role
- [ ] Regular access reviews (quarterly)

#### 2. **Security Awareness Training**
- [ ] All staff must complete HIPAA training annually
- [ ] Document training completion
- [ ] Cover: password security, PHI handling, incident reporting

#### 3. **Incident Response Plan**
- [ ] Document incident detection procedures
- [ ] Define escalation paths
- [ ] Create breach notification templates
- [ ] Maintain incident log with remediation steps

#### 4. **Workforce Authorization**
- [ ] Define authorized users per role
- [ ] Implement termination procedures (disable accounts)
- [ ] Maintain user access records
- [ ] Review authorization quarterly

### Physical Controls

#### 1. **Device & Media Controls**
- [ ] Encrypt all workstations accessing PHI
- [ ] Enable full-disk encryption (FileVault on macOS, BitLocker on Windows)
- [ ] Implement screen locks (5-minute timeout)
- [ ] Disable USB/CD access unless necessary
- [ ] Secure disposal procedures for old storage media

#### 2. **Facility Access Controls**
- [ ] Limit physical access to servers/databases
- [ ] Use security badges or biometric access
- [ ] Maintain visitor logs
- [ ] Video surveillance in server rooms

#### 3. **Workstation Security**
- [ ] Keep OS and software patched
- [ ] Install and maintain antivirus software
- [ ] Disable unnecessary services
- [ ] Configure firewall rules

### Technical Controls

#### 1. **Encryption** [OK] Partially Implemented
**In Transit (HTTPS)**: [OK] Implemented (#89). When `DEBUG` is off (the default), `settings.py` redirects HTTP to HTTPS, marks session and CSRF cookies secure and sends HSTS. See [Settings Configuration](#settings-configuration).

**At Rest**:
- Database field encryption: [OK] Already in place
- Database backup encryption: [WARN] Needs implementation
- Log encryption: [WARN] Needs implementation

#### 2. **Access Controls** [WARN] Needs Enhancement
Current: `LoginRequiredMixin` for all views
Needed: 
- Fine-grained permissions (view own patients only, edit restrictions)
- API token authentication if building APIs

Session timeout: [OK] 30 minutes of inactivity (#89)

#### 3. **Audit Controls** [OK] Partially Implemented
Current: `AuditLog` model tracks access
Needed:
- Implement middleware to auto-populate audit logs
- Regular audit log review procedures
- Logs protected from tampering (immutable or backup strategy)

#### 4. **Integrity Controls**
- [ ] Implement checksums for critical data
- [ ] Version control for code (Git)
- [ ] Regular database consistency checks
- [ ] Backup integrity verification

---

## Implementation Checklist

### Priority 1: Critical (Implement ASAP)

- [x] **HTTPS/SSL Certificate**
  - [x] Obtain SSL certificate (provided by Railway)
  - [x] Enable HTTPS in production
  - [x] Redirect HTTP to HTTPS
  - [x] Set secure cookie flags in settings.py

- [ ] **Database Encryption**
  - [ ] Ensure all PHI fields use `EncryptedDateField` or similar
  - [ ] Verify encryption key management
  - [ ] Test decryption to ensure keys are safe

- [ ] **Audit Logging Middleware**
  - [ ] Auto-capture all HTTP requests/responses
  - [ ] Log user, timestamp, action, result
  - [ ] Populate `AuditLog` model automatically

- [ ] **Access Control Enhancement**
  - [ ] Add permission checks for patient ownership
  - [ ] Implement decorator for role-based access
  - [ ] Restrict users to their own patient records

- [x] **Session Security**
  - [x] Set session timeout (30 minutes of inactivity)
  - [x] Enable session CSRF protection (`CsrfViewMiddleware`)
  - [x] Invalidate sessions on logout (Django's `logout()` flushes the session)

### Priority 2: Important (Within 1 month)

- [ ] **Backup & Recovery**
  - [ ] Document backup procedures
  - [ ] Encrypt all backups
  - [ ] Test restore procedures quarterly
  - [ ] Off-site backup storage

- [ ] **Password Policy**
  - [ ] Enforce minimum 12-character passwords
  - [ ] Require complexity (uppercase, lowercase, number, special char)
  - [ ] Implement password history (last 12)
  - [ ] Require password change every 90 days

- [ ] **Role-Based Access Control (RBAC)**
  - [ ] Define Django Groups: Admin, Provider, Staff
  - [ ] Assign permissions to groups
  - [ ] Implement permission checks in templates/views
  - [ ] Document role definitions

- [ ] **Data Retention Policy**
  - [ ] Define how long patient records are kept
  - [ ] Implement automatic data deletion
  - [ ] Create archival procedures
  - [ ] Document retention schedule

---

## Security Best Practices

### Code & Development

```python
# [OK] DO: Encrypt sensitive fields
from encrypted_model_fields.fields import EncryptedCharField

class Patient(models.Model):
    ssn = EncryptedCharField(max_length=11)  # [OK] Encrypted
    phone = models.CharField(max_length=20)   # [WARN] Consider encrypting

# [OK] DO: Use Django's permission system
from django.contrib.auth.decorators import permission_required

@permission_required('registryform.view_patient')
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, 'patient_detail.html', {'patient': patient})

# [OK] DO: Log all access
from registryform.middleware import AuditLoggingMiddleware
# Middleware auto-captures all requests

# [NO] DON'T: Store PHI in logs
import logging
logger = logging.getLogger(__name__)

# [NO] DON'T: Log patient data
logger.info(f"Patient: {patient.first_name}")  # [NO] BAD

# [OK] DO: Log action, not data
logger.info(f"User {user.id} accessed patient record")  # [OK] GOOD

# [NO] DON'T: Hardcode secrets
SECRET_KEY = "my-secret-key"  # [NO] BAD

# [OK] DO: Use environment variables
import os
SECRET_KEY = os.environ.get('SECRET_KEY')  # [OK] GOOD

# [OK] DO: Validate all input
from django.core.exceptions import ValidationError

def clean_patient_form(data):
    if not data.get('first_name'):
        raise ValidationError("First name required")
    # Sanitize inputs
```

### Settings Configuration

What `cardiologydesk/settings.py` actually does. `python manage.py check --deploy` with production settings reports no issues, and `ProductionSettingsTests` checks this.

```python
# [OK] Debug off unless DEBUG=1; refuses to start without SECRET_KEY,
#      FIELD_ENCRYPTION_KEY and DATABASE_URL when debug is off

# [OK] Session security (all environments)
SESSION_COOKIE_AGE = 30 * 60            # 30 minutes...
SESSION_SAVE_EVERY_REQUEST = True       # ...of inactivity
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
# SESSION_COOKIE_HTTPONLY is True by Django default

# [OK] HTTPS & cookies (when DEBUG is off)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')  # Railway terminates TLS
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600              # SECURE_HSTS_SECONDS variable; raise to 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True   # once HTTPS is confirmed working
# HSTS preload deliberately off (security.W021 silenced)

# [OK] Encryption key management
FIELD_ENCRYPTION_KEY = os.environ.get('FIELD_ENCRYPTION_KEY')
```

Not implemented yet:

- [ ] Content Security Policy header
- [ ] Application log configuration that keeps PHI out of logs (Django's default logging is used)


### Query Security

```python
# [OK] DO: Use ORM to prevent SQL injection
patients = Patient.objects.filter(last_name=search_term)  # [OK] SAFE

# [NO] DON'T: Use raw SQL with string formatting
patients = Patient.objects.raw(
    f"SELECT * FROM registryform_patient WHERE last_name = '{search_term}'"
)  # [NO] SQL INJECTION RISK

# [OK] DO: Restrict to user's own data
def get_user_patients(user):
    return Patient.objects.filter(assigned_provider=user)

# [NO] DON'T: Return all patients
def get_patients():
    return Patient.objects.all()  # [NO] Everyone sees all patients
```

---

## Data Handling Guidelines

### Patient Data Classification

| Data Type | Sensitivity | Encryption | Access Control |
|-----------|-------------|-----------|-----------------|
| Name | Medium | Optional | Provider/Admin |
| DOB | High | [OK] Required | Provider/Admin |
| Age | Medium | [OK] Required | Provider/Admin |
| Medical History | High | [OK] Required | Treating Provider |
| Contact Info | Medium | Optional | Admin/Provider |
| SSN (if stored) | Critical | [OK] Required | Admin Only |

### Handling Requests

**Data Access Request**:
- Patient can request copy of their data
- Provide within 30 days
- Use secure delivery method (encrypted email, in-person)
- Log the request

**Data Correction Request**:
- Patient can request corrections
- Implement and document changes
- Add amendment note (don't delete original)
- Notify relevant parties

**Data Deletion Request**:
- If legal requirement allows
- Archive instead of deleting (for audit trail)
- Document deletion rationale
- Update data retention records

### Breach Procedures

1. **Detect**: Monitor audit logs for anomalies
2. **Contain**: Disable compromised accounts, change credentials
3. **Assess**: Determine scope and severity
4. **Notify**: Inform affected individuals within 60 days
5. **Document**: Create incident report
6. **Remediate**: Fix root cause, implement controls

---

## Environment Setup for HIPAA Compliance

### Development Environment

```bash
# Development: turn debug on; development fallbacks are used for the keys
# and SQLite for the database. Never use real patient data here.
DEBUG=1
```

### Production Environment

```bash
# Railway variables. DEBUG is off when unset.
SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(50))">
FIELD_ENCRYPTION_KEY=<python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())">
DATABASE_URL=<provided by Railway PostgreSQL>
SECURE_HSTS_SECONDS=31536000   # optional, once HTTPS is confirmed working
```

---

## Monitoring & Alerts

### Key Metrics to Monitor

1. **Access Anomalies**
   - Multiple failed login attempts: [OK] recorded in the admin under *Failed login attempts*; an account is locked for 15 minutes after 5 failures (#90)
   - Access from unusual locations/times
   - Elevated data downloads

2. **System Health**
   - Database backup failures
   - Encryption key access failures
   - SSL certificate expiration

3. **Performance**
   - Query response times
   - Database size growth
   - Storage capacity

### Tools

```python
# Suggested monitoring additions
- django-axes: Track failed login attempts ([OK] covered by accounts.FailedLoginAttempt and login_throttle.py)
- django-defender: Rate limiting
- sentry: Error tracking
- prometheus: Metrics collection
```

---

## References & Resources

- [HHS HIPAA Security Rule](https://www.hhs.gov/hipaa/for-professionals/security/index.html)
- [HIPAA Privacy Rule](https://www.hhs.gov/hipaa/for-professionals/privacy/index.html)
- [Django Security Documentation](https://docs.djangoproject.com/en/stable/topics/security/)
- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [NIST Cybersecurity Framework](https://www.nist.gov/cyberframework)

---

## Compliance Certification

- [ ] HIPAA Security Rule: In Progress
- [ ] HIPAA Privacy Rule: In Progress
- [ ] Business Associate Agreement (BAA): Required if using third-party services
- [ ] Regular security assessments: Quarterly
- [ ] Staff HIPAA training: Annually

**Note**: This application is still under development. Full HIPAA compliance requires comprehensive security controls beyond code. Consult with a HIPAA compliance officer or security professional before handling real patient data.

---

*This document should be reviewed and updated quarterly or whenever there are significant security or regulatory changes.*
