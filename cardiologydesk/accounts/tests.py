import os
import secrets
import subprocess
import sys
import uuid
from datetime import timedelta

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from django.urls import reverse

from .models import RegistrationToken

User = get_user_model()


class RegistrationTokenModelTest(TestCase):
    def test_token_auto_generated(self):
        token = RegistrationToken.objects.create(email='user@example.com')
        self.assertIsNotNone(token.token)
        self.assertIsInstance(token.token, uuid.UUID)

    def test_token_defaults_unused(self):
        token = RegistrationToken.objects.create(email='user@example.com')
        self.assertFalse(token.is_used)

    def test_str_representation(self):
        token = RegistrationToken.objects.create(email='user@example.com')
        self.assertIn('user@example.com', str(token))
        self.assertIn(str(token.token), str(token))


class RegistrationFormValidationTest(TestCase):
    def _post_register(self, data):
        return self.client.post(reverse('accounts:register'), data)

    def test_valid_token_registers_user(self):
        reg_token = RegistrationToken.objects.create(email='newuser@example.com')
        response = self._post_register({
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'Str0ngP@ssw0rd!',
            'password2': 'Str0ngP@ssw0rd!',
            'token': str(reg_token.token),
        })
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertTrue(User.objects.filter(username='newuser').exists())
        reg_token.refresh_from_db()
        self.assertTrue(reg_token.is_used)

    def test_invalid_token_rejected(self):
        response = self._post_register({
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'Str0ngP@ssw0rd!',
            'password2': 'Str0ngP@ssw0rd!',
            'token': str(uuid.uuid4()),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())
        self.assertContains(response, 'Invalid registration token')

    def test_used_token_rejected(self):
        reg_token = RegistrationToken.objects.create(
            email='newuser@example.com', is_used=True
        )
        response = self._post_register({
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'Str0ngP@ssw0rd!',
            'password2': 'Str0ngP@ssw0rd!',
            'token': str(reg_token.token),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())
        self.assertContains(response, 'already been used')

    def test_email_mismatch_rejected(self):
        reg_token = RegistrationToken.objects.create(email='correct@example.com')
        response = self._post_register({
            'username': 'newuser',
            'email': 'wrong@example.com',
            'password1': 'Str0ngP@ssw0rd!',
            'password2': 'Str0ngP@ssw0rd!',
            'token': str(reg_token.token),
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())
        self.assertContains(response, 'does not match')

    def test_missing_token_rejected(self):
        response = self._post_register({
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'Str0ngP@ssw0rd!',
            'password2': 'Str0ngP@ssw0rd!',
            'token': '',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_token_case_insensitive_email(self):
        """Token email match should be case-insensitive."""
        reg_token = RegistrationToken.objects.create(email='User@Example.COM')
        response = self._post_register({
            'username': 'newuser',
            'email': 'user@example.com',
            'password1': 'Str0ngP@ssw0rd!',
            'password2': 'Str0ngP@ssw0rd!',
            'token': str(reg_token.token),
        })
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertTrue(User.objects.filter(username='newuser').exists())



class SessionTimeoutTests(TestCase):
    """Users are logged out after 30 minutes of inactivity (#89)."""

    def setUp(self):
        self.user = User.objects.create_user(username='staff', password='Str0ngP@ssw0rd!')
        self.client.force_login(self.user)
        self.desk_url = reverse('desk')

    def _session(self):
        return Session.objects.get(session_key=self.client.session.session_key)

    def _set_expiry(self, expire_date):
        Session.objects.filter(session_key=self.client.session.session_key).update(expire_date=expire_date)

    def test_settings(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)

    def test_activity_restarts_the_30_minutes(self):
        # 29 minutes idle: one minute left.
        self._set_expiry(timezone.now() + timedelta(minutes=1))
        response = self.client.get(self.desk_url)
        self.assertEqual(response.status_code, 200)
        remaining = self._session().expire_date - timezone.now()
        self.assertGreater(remaining, timedelta(minutes=29))
        self.assertLessEqual(remaining, timedelta(minutes=30))

    def test_logged_out_after_30_minutes_idle(self):
        self._set_expiry(timezone.now() - timedelta(seconds=1))
        response = self.client.get(self.desk_url)
        self.assertRedirects(
            response, f"{settings.LOGIN_URL}?next={self.desk_url}", fetch_redirect_response=False,
        )

    def test_session_cookie_ends_with_browser(self):
        response = self.client.get(self.desk_url)
        cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertEqual(cookie['max-age'], '')
        self.assertEqual(cookie['expires'], '')


class ProductionSettingsTests(SimpleTestCase):
    """Settings outside the test runner, as production loads them (#89)."""

    SECRET_VARS = ('DEBUG', 'SECRET_KEY', 'FIELD_ENCRYPTION_KEY', 'DATABASE_URL')

    def _manage(self, *args, **env_vars):
        env = {k: v for k, v in os.environ.items() if k not in self.SECRET_VARS}
        env.update(env_vars)
        return subprocess.run(
            [sys.executable, 'manage.py', *args],
            cwd=settings.BASE_DIR, env=env, capture_output=True, text=True, timeout=120,
        )

    def _production_env(self):
        # Throwaway values generated per run; no real secret is used.
        return {
            'DEBUG': '0',
            'SECRET_KEY': secrets.token_urlsafe(50),
            'FIELD_ENCRYPTION_KEY': Fernet.generate_key().decode(),
            'DATABASE_URL': 'postgres://user:password@localhost:5432/cardiologydesk',
            'RAILWAY_PUBLIC_DOMAIN': 'cardiologydesk.example.com',
        }

    def test_deploy_check_passes(self):
        result = self._manage('check', '--deploy', '--fail-level', 'WARNING', **self._production_env())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_debug_defaults_to_off(self):
        env = self._production_env()
        del env['DEBUG']
        result = self._manage(
            'shell', '-c',
            'from django.conf import settings as s; '
            'print(s.DEBUG, s.SECURE_SSL_REDIRECT, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE)',
            **env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        # `shell` may print an import summary first; the values are on the last line.
        self.assertEqual(result.stdout.splitlines()[-1].split(), ['False', 'True', 'True', 'True'])

    def test_refuses_to_start_without_production_secrets(self):
        for missing in ('SECRET_KEY', 'FIELD_ENCRYPTION_KEY', 'DATABASE_URL'):
            with self.subTest(missing=missing):
                env = self._production_env()
                del env['DEBUG']
                del env[missing]
                result = self._manage('check', **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('ImproperlyConfigured', result.stderr)
                self.assertIn(missing, result.stderr)
