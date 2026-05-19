---
description: Audit Django templates in registryform/templates/ for CSRF token presence, PHI exposure via |safe, missing base.html inheritance, hardcoded URLs, and XSS vectors. Runs grep checks then walks through a manual compliance checklist.
when_to_use: Use when asked to "check templates", "template audit", "template security", or after adding or modifying any .html file. Also use as part of a HIPAA review when template changes are included.
allowed-tools: Bash, Read
---

# Check Templates

Audit Django templates in `registryform/templates/` for security and compliance issues.

## Automated grep checks

```bash
cd /home/user/cardiologydesk

# 1. POST forms missing csrf_token
grep -rn '<form' registryform/templates/ | grep -v '#'
grep -rn 'csrf_token' registryform/templates/

# 2. Templates not extending base.html
grep -rL 'extends "base.html"' registryform/templates/registryform/

# 3. Raw PHI field names rendered without escaping (autoescaped by default, but check |safe)
grep -rn '|safe' registryform/templates/

# 4. Hardcoded URLs instead of {% url %} tags
grep -rn 'href="/' registryform/templates/

# 5. Templates that output {{ request.user }} or session data in unexpected places
grep -rn 'request\.' registryform/templates/
```

## Manual checklist

### CSRF
- [ ] Every `<form method="post">` has `{% csrf_token %}` on the next line.
- [ ] No form uses `method="get"` for state-changing actions.

### PHI exposure
- [ ] No encrypted field value is passed through `|safe` — Django's autoescaping is sufficient.
- [ ] No template renders raw `medicalhistory`, `dateofbirth`, `details`, `reason`, or `notes` in a context visible to unauthenticated users (e.g., in a meta tag, JSON embed, or open endpoint).
- [ ] Patient age is displayed via `patient.computed_age`, not a stored field.

### Authentication
- [ ] All templates that display patient/visit/admission/billing data are only reachable through views with `LoginRequiredMixin` — verify by tracing the URL → view → template path.
- [ ] No template includes a direct link to a PHI view that bypasses auth (e.g., hardcoded `/patient/1/`).

### Inheritance and structure
- [ ] Every template extends `base.html`.
- [ ] No inline `<style>` or `<script>` blocks introduce XSS vectors.
- [ ] Bootstrap classes come from the vendored files already in `static/`, not a CDN.

### URL hygiene
- [ ] All internal links use `{% url 'name' %}`, not hardcoded paths.
- [ ] Delete confirmations use POST, not GET.

## Fix patterns

**Missing csrf_token:**
```html
<form method="post">
  {% csrf_token %}   {# add this line #}
  ...
```

**Unsafe |safe on PHI:**
```html
{# Remove |safe from any field that could contain patient data #}
{{ visit.details }}        {# correct — autoescaped #}
{{ visit.details|safe }}   {# wrong — remove |safe #}
```
