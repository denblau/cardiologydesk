#!/bin/sh
set -e

# Wait for possible DB or other services if needed (simple sleep can be added if required)

echo "Running migrations..."
python manage.py migrate --noinput

# If static files are used in production, uncomment below
# echo "Collecting static files..."
# python manage.py collectstatic --noinput

# Start the server: prefer gunicorn if installed, otherwise use runserver
if [ -n "$DEBUG" ] && [ "$DEBUG" = "1" ]; then
  echo "Starting development server..."
  exec python manage.py runserver 0.0.0.0:8000
else
  if command -v gunicorn >/dev/null 2>&1; then
    echo "Starting gunicorn..."
    exec gunicorn cardiologydesk.wsgi:application --bind 0.0.0.0:8000 --workers 3
  else
    echo "Gunicorn not found, starting Django dev server..."
    exec python manage.py runserver 0.0.0.0:8000
  fi
fi
