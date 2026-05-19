#!/usr/bin/env bash
# Automated template security checks. Run from repo root.
ROOT="$(git rev-parse --show-toplevel)/cardiologydesk/registryform/templates"
PASS=0; FAIL=0

check() {
  local label="$1"; shift
  if "$@" &>/dev/null; then
    echo "FAIL: $label"; FAIL=$((FAIL+1))
  else
    echo "OK:   $label"; PASS=$((PASS+1))
  fi
}

echo "==> Checking for |safe on PHI fields"
grep -rn "medicalhistory|safe\|dateofbirth|safe\|\.details|safe\|\.reason|safe\|\.notes|safe" "$ROOT" \
  && echo "FAIL: |safe on PHI field" && FAIL=$((FAIL+1)) \
  || echo "OK:   no |safe on known PHI fields"

echo ""
echo "==> Templates missing {% csrf_token %} near POST forms"
for f in $(grep -rl 'method="post"\|method=.post.' "$ROOT"); do
  if ! grep -q "csrf_token" "$f"; then
    echo "FAIL: $f — POST form missing csrf_token"
    FAIL=$((FAIL+1))
  fi
done
[ $FAIL -eq 0 ] && echo "OK:   all POST forms have csrf_token"

echo ""
echo "==> Templates not extending base.html"
grep -rL 'extends "base.html"' "$ROOT/registryform/" \
  && echo "FAIL: above templates don't extend base.html" \
  || echo "OK:   all templates extend base.html"

echo ""
echo "==> Hardcoded internal hrefs"
grep -rn 'href="/' "$ROOT" || echo "OK:   no hardcoded hrefs found"

echo ""
echo "Summary: $PASS passed, $FAIL failed"
[ $FAIL -eq 0 ] && exit 0 || exit 1
