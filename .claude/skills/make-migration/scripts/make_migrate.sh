#!/usr/bin/env bash
# Run from repo root: bash .claude/commands/make-migration/scripts/make_migrate.sh
set -e

cd "$(dirname "$0")/../../../cardiologydesk"

: "${FIELD_ENCRYPTION_KEY:?FIELD_ENCRYPTION_KEY must be set}"

echo "==> makemigrations"
python manage.py makemigrations

echo "==> migrate"
python manage.py migrate

echo "==> verify no pending migrations"
python manage.py migrate --check

echo "==> run tests"
python manage.py test
