#!/usr/bin/env bash
# Quick automated HIPAA grep checks. Run from repo root.
set -e
ROOT="$(git rev-parse --show-toplevel)/cardiologydesk"

echo "==> 1. PHI fields still encrypted"
grep -n "EncryptedTextField\|EncryptedDateField" "$ROOT/registryform/models.py"

echo ""
echo "==> 2. AuditLoggingMiddleware present in MIDDLEWARE"
grep -n "AuditLoggingMiddleware" "$ROOT/cardiologydesk/settings.py"

echo ""
echo "==> 3. LoginRequiredMixin on all PHI views"
grep -n "LoginRequiredMixin" "$ROOT/registryform/views.py"

echo ""
echo "==> 4. No |safe on PHI-bearing template variables"
grep -rn "|safe" "$ROOT/registryform/templates/" && echo "WARNING: |safe found — review manually" || echo "OK — no |safe found"

echo ""
echo "==> 5. SECRET_KEY not hardcoded"
grep -n "SECRET_KEY\s*=" "$ROOT/cardiologydesk/settings.py"

echo ""
echo "==> 6. FIELD_ENCRYPTION_KEY not hardcoded"
grep -n "FIELD_ENCRYPTION_KEY\s*=" "$ROOT/cardiologydesk/settings.py"

echo ""
echo "==> 7. HistoricalRecords on PHI models"
grep -n "HistoricalRecords" "$ROOT/registryform/models.py"
