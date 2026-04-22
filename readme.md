Local quick start
-----------------

Run the app locally from the project root:

```bash
cd cardiologydesk
python manage.py migrate
python manage.py runserver
```

The development server is available at:

```text
http://127.0.0.1:8000
```

Railway deployment
------------------

This repository now includes a `Procfile` for Railway:

```text
web: cd cardiologydesk && gunicorn cardiologydesk.wsgi:application --bind 0.0.0.0:${PORT:-8000}
```

Configure these Railway environment variables:

- `SECRET_KEY` (required in production)
- `FIELD_ENCRYPTION_KEY` (required in production)
- `DEBUG` (set to `0` in production)
- `DATABASE_URL` (provided by Railway PostgreSQL)
- `ALLOWED_HOSTS` (optional comma-separated hosts)
- `CSRF_TRUSTED_ORIGINS` (optional comma-separated origins)

`RAILWAY_PUBLIC_DOMAIN` is used automatically for `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` when available.

Run these commands on every deployment (for example as a Railway deploy/release command):

```bash
cd cardiologydesk
python manage.py migrate --noinput
python manage.py collectstatic --noinput
```
