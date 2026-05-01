import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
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

