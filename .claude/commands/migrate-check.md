---
description: Check for missing migrations and keep docs/schema.md in sync
---

From `cardiologydesk/`, run `python manage.py makemigrations --check --dry-run`.
If model changes are pending, create the migration and update `docs/schema.md`
to match, per AGENTS.md.
