Local quick start
-----------------

Install the dependencies (runtime plus development tools such as ruff) and run the app locally from the project root:

```bash
pip install -r requirements-dev.txt
cd cardiologydesk
export DEBUG=1
python manage.py migrate
python manage.py runserver
```

The development server is available at:

```text
http://127.0.0.1:8000
```

`DEBUG` is off unless set to `1`. Without it the app runs with production settings and refuses to start without `SECRET_KEY`, `FIELD_ENCRYPTION_KEY` and `DATABASE_URL`. Set `DEBUG=1` in every shell you use for development (or in your virtualenv's activate script). `python manage.py test` needs no setup: the test runner uses the development settings by default.

Railway deployment
------------------

This repository now includes a `Procfile` for Railway:

```text
web: cd cardiologydesk && python manage.py collectstatic --noinput && gunicorn cardiologydesk.wsgi:application --bind 0.0.0.0:${PORT:-8000}
```

`collectstatic` runs on every start: with `DEBUG` off, WhiteNoise only serves files collected into `staticfiles/`, so without it pages load with no CSS or JavaScript.

Configure these Railway environment variables:

- `SECRET_KEY` (required in production)
- `FIELD_ENCRYPTION_KEY` (required in production)
- `DEBUG` (leave unset or set to `0` in production; it is off by default)
- `DATABASE_URL` (provided by Railway PostgreSQL)
- `ALLOWED_HOSTS` (optional comma-separated hosts)
- `CSRF_TRUSTED_ORIGINS` (optional comma-separated origins)
- `SECURE_HSTS_SECONDS` (optional, default `3600`; raise to `31536000` once HTTPS is confirmed working)

`RAILWAY_PUBLIC_DOMAIN` is used automatically for `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` when available.

With `DEBUG` off the app only works over HTTPS: it redirects HTTP to HTTPS, sends cookies over HTTPS only and sets HSTS. Railway serves its domains over HTTPS and passes the original scheme in `X-Forwarded-Proto`, which the app trusts. Users are logged out after 30 minutes of inactivity and when they close the browser.

Check the production settings with:

```bash
cd cardiologydesk
python manage.py check --deploy
```

Run migrations on every deployment (for example as a Railway pre-deploy command):

```bash
cd cardiologydesk
python manage.py migrate --noinput
```
