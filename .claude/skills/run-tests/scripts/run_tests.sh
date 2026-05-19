#!/usr/bin/env bash
# Run from repo root: bash .claude/commands/run-tests/scripts/run_tests.sh [app]
# app defaults to all; pass "registryform" or "accounts" to narrow scope.
set -e

cd "$(dirname "$0")/../../../cardiologydesk"

if [ -z "$FIELD_ENCRYPTION_KEY" ]; then
  echo "==> generating temporary FIELD_ENCRYPTION_KEY for test run"
  export FIELD_ENCRYPTION_KEY="$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
fi

APP="${1:-}"
echo "==> python manage.py test ${APP}"
python manage.py test ${APP}
