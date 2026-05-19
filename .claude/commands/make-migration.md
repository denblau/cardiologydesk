---
description: Make and apply Django database migrations after any model change in registryform or accounts. Runs makemigrations, reviews the generated file, applies it, and verifies no pending migrations remain.
when_to_use: Use after modifying models.py (new field, changed field type, new model, deleted model). Also use when "migrate", "makemigrations", "pending migrations", or "unapplied migrations" comes up.
allowed-tools: Bash, Read
---

# Make and Apply Migrations

Use this after changing any model in `registryform/models.py` or `accounts/models.py`.

## Steps

1. **Create the migration**
   ```bash
   cd /home/user/cardiologydesk/cardiologydesk && python manage.py makemigrations
   ```

2. **Review the generated file** — confirm it only touches the models you changed.

3. **Apply**
   ```bash
   python manage.py migrate
   ```

4. **Verify no pending migrations remain**
   ```bash
   python manage.py migrate --check
   ```

5. **Run tests** to confirm nothing broke.
   ```bash
   python manage.py test
   ```

## Notes

- Never edit a migration file that has already been applied in production.
- If you need to squash or rename migrations, coordinate with the team first.
- `FIELD_ENCRYPTION_KEY` must be set in the environment before running migrate, because encrypted fields are initialized at startup.
