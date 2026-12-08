import os
import secrets
import subprocess
import sys
import uuid
from datetime import timedelta
from unittest import mock

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import IntegrityError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from django.urls import reverse

from .forms import CustomRegisterForm
from .login_throttle import LOCKOUT_PERIOD, LOCKOUT_THRESHOLD
from .models import FailedLoginAttempt, RegistrationToken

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


PASSWORD = 'Str0ngP@ssw0rd!'


class LoginTests(TestCase):
    """Login by username or email (#90)."""

    def setUp(self):
        self.user = User.objects.create_user(username='drana', email='Ana@Example.com', password=PASSWORD)

    def _login(self, username, password=PASSWORD, **extra):
        return self.client.post(reverse('accounts:login'), {'username': username, 'password': password}, **extra)

    def _logged_in(self):
        return '_auth_user_id' in self.client.session

    def test_login_with_username(self):
        response = self._login('drana')
        self.assertRedirects(response, settings.LOGIN_REDIRECT_URL, fetch_redirect_response=False)
        self.assertTrue(self._logged_in())

    def test_login_with_email_is_case_insensitive(self):
        self._login('ana@EXAMPLE.com')
        self.assertTrue(self._logged_in())

    def test_wrong_password_is_rejected_and_recorded(self):
        response = self._login('drana', 'wrong', REMOTE_ADDR='203.0.113.7')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self._logged_in())
        attempt = FailedLoginAttempt.objects.get()
        self.assertEqual((attempt.username, attempt.user, attempt.ip_address), ('drana', self.user, '203.0.113.7'))

    def test_unknown_user_is_rejected_and_recorded_without_account(self):
        self._login('nobody@example.com', 'wrong')
        self.assertFalse(self._logged_in())
        attempt = FailedLoginAttempt.objects.get()
        self.assertEqual(attempt.username, 'nobody@example.com')
        self.assertIsNone(attempt.user)

    def test_inactive_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save()
        self._login('drana')
        self.assertFalse(self._logged_in())

    def test_failed_login_records_client_address_from_proxy(self):
        self._login('drana', 'wrong', REMOTE_ADDR='10.0.0.1', HTTP_X_FORWARDED_FOR='198.51.100.1, 203.0.113.9')
        self.assertEqual(FailedLoginAttempt.objects.get().ip_address, '203.0.113.9')

    def test_unparseable_address_is_not_recorded(self):
        self._login('drana', 'wrong', HTTP_X_FORWARDED_FOR='not-an-ip')
        self.assertIsNone(FailedLoginAttempt.objects.get().ip_address)

    def test_password_is_never_stored(self):
        self._login('drana', 'secret-guess-123')
        values = FailedLoginAttempt.objects.values_list('username', 'ip_address').get()
        self.assertNotIn('secret-guess-123', ' '.join(str(v) for v in values))


class LoginLockoutTests(TestCase):
    """Five failed logins lock the account for 15 minutes (#90)."""

    def setUp(self):
        self.user = User.objects.create_user(username='drana', email='ana@example.com', password=PASSWORD)

    def _login(self, username='drana', password=PASSWORD):
        return self.client.post(reverse('accounts:login'), {'username': username, 'password': password})

    def _fail(self, times, username='drana'):
        for _ in range(times):
            self._login(username, 'wrong')

    def _logged_in(self):
        return '_auth_user_id' in self.client.session

    def test_settings(self):
        self.assertEqual(LOCKOUT_THRESHOLD, 5)
        self.assertEqual(LOCKOUT_PERIOD, timedelta(minutes=15))

    def test_four_failures_do_not_lock(self):
        self._fail(4)
        self._login()
        self.assertTrue(self._logged_in())

    def test_five_failures_lock_even_the_right_password(self):
        self._fail(5)
        response = self._login()
        self.assertFalse(self._logged_in())
        self.assertContains(response, 'Too many failed login attempts')
        self.assertEqual(FailedLoginAttempt.objects.count(), 6)

    def test_username_and_email_share_one_count(self):
        self._fail(3, 'drana')
        self._fail(2, 'ANA@example.com')
        self._login()
        self.assertFalse(self._logged_in())

    def test_lock_ends_15_minutes_after_last_attempt(self):
        self._fail(5)
        FailedLoginAttempt.objects.update(timestamp=timezone.now() - LOCKOUT_PERIOD - timedelta(seconds=1))
        self._login()
        self.assertTrue(self._logged_in())

    def test_successful_login_starts_the_count_again(self):
        self._fail(4)
        self._login()
        self.client.post(reverse('accounts:logout'))
        self._fail(1)
        self._login()
        self.assertTrue(self._logged_in())

    def test_unknown_name_locks_without_revealing_accounts(self):
        self._fail(5, 'ghost')
        response = self._login('ghost', 'whatever')
        self.assertContains(response, 'Too many failed login attempts')

    def test_other_accounts_are_not_locked(self):
        User.objects.create_user(username='drbob', email='bob@example.com', password=PASSWORD)
        self._fail(5)
        self._login('drbob')
        self.assertTrue(self._logged_in())


class LogoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='drana', email='ana@example.com', password=PASSWORD)
        self.client.force_login(self.user)

    def test_get_does_not_log_out(self):
        response = self.client.get(reverse('accounts:logout'))
        self.assertEqual(response.status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)

    def test_post_logs_out(self):
        response = self.client.post(reverse('accounts:logout'))
        self.assertRedirects(response, reverse('home'), fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_menu_logout_is_a_post_form_with_csrf_token(self):
        response = self.client.get(reverse('desk'))
        html = response.content.decode()
        form_start = html.index(f'action="{reverse("accounts:logout")}"')
        form = html[html.rindex('<form', 0, form_start):html.index('</form>', form_start)]
        self.assertIn('method="post"', form)
        self.assertIn('csrfmiddlewaretoken', form)


class RegistrationTokenSafetyTests(TestCase):
    """A token is used at most once, even concurrently, and expires (#90)."""

    def setUp(self):
        self.token = RegistrationToken.objects.create(email='new@example.com')

    def _register(self, username='newuser'):
        return self.client.post(reverse('accounts:register'), {
            'username': username,
            'email': 'new@example.com',
            'password1': PASSWORD,
            'password2': PASSWORD,
            'token': str(self.token.token),
        })

    def _age_token(self, age):
        RegistrationToken.objects.filter(pk=self.token.pk).update(created_at=timezone.now() - age)
        self.token.refresh_from_db()

    def test_token_expires_after_7_days(self):
        self.assertEqual(self.token.expires_at, self.token.created_at + timedelta(days=7))
        self.assertFalse(self.token.is_expired)
        self._age_token(timedelta(days=7))
        self.assertTrue(self.token.is_expired)

    def test_expired_token_rejected(self):
        self._age_token(timedelta(days=7, seconds=1))
        response = self._register()
        self.assertContains(response, 'This registration token has expired')
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_token_cannot_be_used_twice(self):
        self._register('first')
        response = self._register('second')
        self.assertContains(response, 'already been used')
        self.assertFalse(User.objects.filter(username='second').exists())

    def test_token_claimed_by_a_concurrent_registration_is_refused(self):
        # The other registration claims the token after this form validated.
        original_clean = CustomRegisterForm.clean

        def clean_then_lose_race(form):
            data = original_clean(form)
            RegistrationToken.objects.filter(pk=self.token.pk).update(is_used=True)
            return data

        with mock.patch.object(CustomRegisterForm, 'clean', clean_then_lose_race):
            response = self._register()
        self.assertContains(response, 'no longer valid')
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_failed_account_creation_leaves_token_unused(self):
        with mock.patch.object(CustomRegisterForm, 'save', side_effect=IntegrityError):
            with self.assertRaises(IntegrityError):
                self._register()
        self.token.refresh_from_db()
        self.assertFalse(self.token.is_used)


class AccountsAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(username='admin', email='admin@example.com', password=PASSWORD)
        self.client.force_login(self.admin)

    def test_token_list_shows_expiry(self):
        RegistrationToken.objects.create(email='new@example.com')
        response = self.client.get(reverse('admin:accounts_registrationtoken_changelist'))
        self.assertContains(response, 'Expires at')

    def test_new_token_records_who_issued_it(self):
        self.client.post(reverse('admin:accounts_registrationtoken_add'), {'email': 'new@example.com'})
        self.assertEqual(RegistrationToken.objects.get().created_by, self.admin)

    def test_failed_logins_are_read_only(self):
        attempt = FailedLoginAttempt.objects.create(username='ghost')
        self.assertEqual(self.client.get(reverse('admin:accounts_failedloginattempt_changelist')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:accounts_failedloginattempt_add')).status_code, 403)
        self.client.post(reverse('admin:accounts_failedloginattempt_change', args=[attempt.pk]), {'username': 'edited'})
        self.client.post(reverse('admin:accounts_failedloginattempt_delete', args=[attempt.pk]), {'post': 'yes'})
        attempt.refresh_from_db()
        self.assertEqual(attempt.username, 'ghost')
