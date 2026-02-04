# HIPAA Compliance Guide - Cardiology Desk

## Overview

This document outlines HIPAA (Health Insurance Portability and Accountability Act) compliance requirements and implementation strategies for the Cardiology Desk Django application. HIPAA protects patient privacy and security of Protected Health Information (PHI).

**Last Updated**: February 4, 2026

---

## Table of Contents

1. [HIPAA Requirements](#hipaa-requirements)
2. [Current Implementation](#current-implementation)
3. [Required Controls](#required-controls)
4. [Implementation Checklist](#implementation-checklist)
5. [Security Best Practices](#security-best-practices)
6. [Data Handling Guidelines](#data-handling-guidelines)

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

## Current Implementation

### ✅ What's Already in Place

#### 1. **Encrypted Fields** (`registryform/models.py`)
```python
from encrypted_model_fields.fields import EncryptedDateField, EncryptedIntegerField

class Patient(models.Model):
    firstname = models.CharField(max_length=100)
    lastname = models.CharField(max_length=100)
    dateofbirth = EncryptedDateField()  # ✅ Encrypted
    age = EncryptedIntegerField()       # ✅ Encrypted
```
- **Status**: Sensitive data encrypted at rest using `django-encrypted-model-fields`
- **Benefit**: Protects against database exposure

#### 2. **Audit Logging** (`registryform/models.py`)
```python
class AuditLog(models.Model):
    user = models.ForeignKey(get_user_model(), on_delete=models.PROTECT)
    action = models.CharField(max_length=10, choices=ACTION_CHOICES)
    path = models.CharField(max_length=255)
    status_code = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
```
- **Status**: Tracks all access to patient data
- **Benefit**: Provides accountability and breach detection

#### 3. **Historical Records** (via `django-simple-history`)
```python
class Patient(models.Model):
    history = HistoricalRecords()

class Visit(models.Model):
    history = HistoricalRecords()
```
- **Status**: Automatic change tracking for all model modifications
- **Benefit**: Complete audit trail of data modifications

#### 4. **Authentication** (`accounts/views.py`)
- Custom user model with email-based login
- Password hashing via Django's built-in system
- Login required for all patient/visit views via `LoginRequiredMixin`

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

#### 1. **Encryption** ✅ Partially Implemented
**In Transit (HTTPS)**:
```bash
# production settings
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
```

**At Rest**:
- Database field encryption: ✅ Already in place
- Database backup encryption: ⚠️ Needs implementation
- Log encryption: ⚠️ Needs implementation

#### 2. **Access Controls** ⚠️ Needs Enhancement
Current: `LoginRequiredMixin` for all views
Needed: 
- Fine-grained permissions (view own patients only, edit restrictions)
- API token authentication if building APIs
- Session timeouts

#### 3. **Audit Controls** ✅ Partially Implemented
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

- [ ] **HTTPS/SSL Certificate**
  - [ ] Obtain SSL certificate (Let's Encrypt free option)
  - [ ] Enable HTTPS in production
  - [ ] Redirect HTTP to HTTPS
  - [ ] Set secure cookie flags in settings.py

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

- [ ] **Session Security**
  - [ ] Set session timeout (15-30 minutes of inactivity)
  - [ ] Enable session CSRF protection
  - [ ] Invalidate sessions on logout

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

### Priority 3: Ongoing (Quarterly/Annually)

- [ ] **Security Audit**
  - [ ] Penetration testing
  - [ ] Code review for vulnerabilities
  - [ ] Dependency vulnerability scanning

- [ ] **Compliance Review**
  - [ ] Access review (who has what permissions)
  - [ ] Audit log analysis
  - [ ] Incident log review

- [ ] **Training & Documentation**
  - [ ] Annual HIPAA training for all users
  - [ ] Security policy updates
  - [ ] Incident response drills

- [ ] **Disaster Recovery Testing**
  - [ ] Test backup restoration
  - [ ] Document RTO/RPO targets

---

## Security Best Practices

### Code & Development

```python
# ✅ DO: Encrypt sensitive fields
from encrypted_model_fields.fields import EncryptedCharField

class Patient(models.Model):
    ssn = EncryptedCharField(max_length=11)  # ✅ Encrypted
    phone = models.CharField(max_length=20)   # ⚠️ Consider encrypting

# ✅ DO: Use Django's permission system
from django.contrib.auth.decorators import permission_required

@permission_required('registryform.view_patient')
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    return render(request, 'patient_detail.html', {'patient': patient})

# ✅ DO: Log all access
from registryform.middleware import AuditLoggingMiddleware
# Middleware auto-captures all requests

# ❌ DON'T: Store PHI in logs
import logging
logger = logging.getLogger(__name__)

# ❌ DON'T: Log patient data
logger.info(f"Patient: {patient.firstname}")  # ❌ BAD

# ✅ DO: Log action, not data
logger.info(f"User {user.id} accessed patient record")  # ✅ GOOD

# ❌ DON'T: Hardcode secrets
SECRET_KEY = "my-secret-key"  # ❌ BAD

# ✅ DO: Use environment variables
import os
SECRET_KEY = os.environ.get('SECRET_KEY')  # ✅ GOOD

# ✅ DO: Validate all input
from django.core.exceptions import ValidationError

def clean_patient_form(data):
    if not data.get('firstname'):
        raise ValidationError("First name required")
    # Sanitize inputs
```

### Settings Configuration

```python
# settings.py - Production HIPAA-compliant config

# ✅ HTTPS & Cookies
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# ✅ Session Security
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 1800  # 30 minutes
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# ✅ Security Headers
SECURE_CONTENT_SECURITY_POLICY = {
    'default-src': ("'self'",),
    'script-src': ("'self'", "'unsafe-inline'"),  # Consider stricter
}

# ✅ Logging (don't log PHI)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': '/var/log/cardiologydesk/app.log',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file'],
            'level': 'INFO',
            'propagate': True,
        },
    },
}

# ✅ Encryption Key Management
import os
FIELD_ENCRYPTION_KEY = os.environ.get('FIELD_ENCRYPTION_KEY')
```

### Query Security

```python
# ✅ DO: Use ORM to prevent SQL injection
patients = Patient.objects.filter(lastname=search_term)  # ✅ SAFE

# ❌ DON'T: Use raw SQL with string formatting
patients = Patient.objects.raw(
    f"SELECT * FROM registryform_patient WHERE lastname = '{search_term}'"
)  # ❌ SQL INJECTION RISK

# ✅ DO: Restrict to user's own data
def get_user_patients(user):
    return Patient.objects.filter(assigned_provider=user)

# ❌ DON'T: Return all patients
def get_patients():
    return Patient.objects.all()  # ❌ Everyone sees all patients
```

---

## Data Handling Guidelines

### Patient Data Classification

| Data Type | Sensitivity | Encryption | Access Control |
|-----------|-------------|-----------|-----------------|
| Name | Medium | Optional | Provider/Admin |
| DOB | High | ✅ Required | Provider/Admin |
| Age | Medium | ✅ Required | Provider/Admin |
| Medical History | High | ✅ Required | Treating Provider |
| Contact Info | Medium | Optional | Admin/Provider |
| SSN (if stored) | Critical | ✅ Required | Admin Only |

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
# .env (local, NEVER commit)
DEBUG=False
SECRET_KEY=your-very-long-random-key
FIELD_ENCRYPTION_KEY=your-encryption-key
DATABASE_URL=sqlite:///db.sqlite3
ALLOWED_HOSTS=localhost,127.0.0.1
```

### Production Environment

```bash
# Use Django-Environ or similar
DEBUG=False
SECRET_KEY=$(openssl rand -base64 32)
FIELD_ENCRYPTION_KEY=$(openssl rand -base64 32)
DATABASE_URL=postgresql://user:pass@host/dbname
ALLOWED_HOSTS=cardiologydesk.example.com
SECURE_SSL_REDIRECT=True
```

---

## Monitoring & Alerts

### Key Metrics to Monitor

1. **Access Anomalies**
   - Multiple failed login attempts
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
- django-axes: Track failed login attempts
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
