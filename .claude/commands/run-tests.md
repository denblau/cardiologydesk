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
