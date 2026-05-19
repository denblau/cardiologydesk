---
description: Run the Django test suite for the cardiologydesk project using python manage.py test. Ensures FIELD_ENCRYPTION_KEY is set before running. Reports pass/fail and highlights migration warnings.
when_to_use: Use after any change to models, views, forms, URLs, middleware, or templates. Also use when asked to "run tests", "check tests", "verify nothing broke", or before finalising a task.
allowed-tools: Bash
---

# Run Tests

Run the full Django test suite for the project.

```bash
cd /home/user/cardiologydesk/cardiologydesk && python manage.py test
```

If only testing a specific app:

```bash
# registryform app only
cd /home/user/cardiologydesk/cardiologydesk && python manage.py test registryform

# accounts app only
cd /home/user/cardiologydesk/cardiologydesk && python manage.py test accounts
```

## What to check after a test run

- All tests pass (`OK`).
- No new warnings about missing migrations (`python manage.py migrate --check`).
- If tests fail, read the traceback carefully before changing code — most failures are caused by missing test data setup, not broken logic.

## Required environment variable

Tests need `FIELD_ENCRYPTION_KEY` set. If running locally without it:

```bash
export FIELD_ENCRYPTION_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
```
