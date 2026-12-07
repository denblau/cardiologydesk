web: cd cardiologydesk && python manage.py collectstatic --noinput && gunicorn cardiologydesk.wsgi:application --bind 0.0.0.0:${PORT:-8000}
