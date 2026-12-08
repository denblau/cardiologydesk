import uuid
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# A registration token can be used once, within this period after it is
# issued (#90). Issue a new token rather than extending an old one.
REGISTRATION_TOKEN_LIFETIME = timedelta(days=7)


class CustomUser(AbstractUser):
    username = models.CharField(max_length=150, unique=True)
    email = models.EmailField(unique=True)
    # Add any additional fields you need
    
    def __str__(self):
        return self.username


class RegistrationToken(models.Model):
    email = models.EmailField(
        verbose_name=_('email'),
        db_index=True,
        help_text=_('The email address this token is issued for.'),
    )
    token = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        verbose_name=_('token'),
        help_text=_('Auto-generated unique token for one-time registration.'),
    )
    is_used = models.BooleanField(
        default=False,
        verbose_name=_('used'),
        help_text=_('Designates whether this token has already been used to register an account.'),
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=_('created at'))
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='registration_tokens',
        verbose_name=_('created by'),
    )

    class Meta:
        verbose_name = _('registration token')
        verbose_name_plural = _('registration tokens')
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.email} – {self.token}'

    @property
    def expires_at(self):
        return self.created_at + REGISTRATION_TOKEN_LIFETIME

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @classmethod
    def valid_since(cls):
        """Tokens created after this moment have not expired yet."""
        return timezone.now() - REGISTRATION_TOKEN_LIFETIME


class FailedLoginAttempt(models.Model):
    """
    Read-only record of a failed login, kept for review and used to lock out
    repeated guessing (#90). The password is never stored.

    Separate from registryform.AuditLog, whose rows always belong to a
    signed-in account; a failed login may name an account that does not exist.
    """

    username = models.CharField(
        max_length=254,
        verbose_name=_('username or email entered'),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='failed_login_attempts',
        verbose_name=_('account'),
        help_text=_('The account the username or email belongs to, if any.'),
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name=_('IP address'))
    timestamp = models.DateTimeField(default=timezone.now, db_index=True, verbose_name=_('time'))

    class Meta:
        verbose_name = _('failed login attempt')
        verbose_name_plural = _('failed login attempts')
        ordering = ['-timestamp']
        indexes = [models.Index(fields=['user', '-timestamp'])]

    def __str__(self):
        return f'{self.username} – {self.timestamp:%Y-%m-%d %H:%M}'
