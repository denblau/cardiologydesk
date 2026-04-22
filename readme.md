(Docker) Quick start
-------------------

Build image and start container (development, binds project directory and sqlite file):

```bash
docker-compose up --build
```

This will:
- Build the image from `Dockerfile`.
- Bind-mount the project into the container so code changes are visible immediately.
- Persist the SQLite database into `./db.sqlite3` on the host.

To run without docker-compose (build image and run container):

```bash
docker build -t cardiologydesk:local .
docker run -p 8000:8000 -v $(pwd)/db.sqlite3:/app/db.sqlite3 cardiologydesk:local
```

Notes:
- The entrypoint script runs `manage.py migrate` on container start.
- For production, consider adding `gunicorn` to `requirements.txt` and setting `DEBUG=0` in the environment.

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
- `DATABASE_URL` (provided by Railway Postgres)
- `DATABASE_SSL_REQUIRE` (optional, defaults to `1`)
- `ALLOWED_HOSTS` (optional comma-separated hosts)
- `CSRF_TRUSTED_ORIGINS` (optional comma-separated origins)

`RAILWAY_PUBLIC_DOMAIN` is used automatically for `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` when available.

Run these commands on every deployment (for example as a Railway deploy/release command):

```bash
cd cardiologydesk
python manage.py migrate --noinput
python manage.py collectstatic --noinput
```
