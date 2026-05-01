import uuid

from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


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