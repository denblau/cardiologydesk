
from django.contrib.auth import get_user_model
from django.test import TestCase

from ..models import (
    AuditLog,
)


class AuditLoggingCoverageTests(TestCase):
    """Every registry view is audited unless it is explicitly exempt (#51)."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="auditor", email="auditor@example.com", password="pw"
        )
        self.client.force_login(self.user)

    def _registry_urls(self):
        from django.urls import reverse

        from .. import urls as registry_urls

        for pattern in registry_urls.urlpatterns:
            kwargs = {name: 999999 for name in pattern.pattern.converters}
            yield pattern.name, reverse(pattern.name, kwargs=kwargs)

    def test_every_registry_url_is_audited_except_exempt(self):
        from ..middleware import AUDIT_EXEMPT_URL_NAMES

        for name, url in self._registry_urls():
            with self.subTest(url=url):
                AuditLog.objects.all().delete()
                self.client.get(url)
                logged = AuditLog.objects.filter(path=url, user=self.user).exists()
                self.assertEqual(logged, name not in AUDIT_EXEMPT_URL_NAMES)

    def test_paths_missed_by_old_keyword_list_are_audited(self):
        for url in (
            "/schedule/",
            "/schedule/events/",
            "/medication-entry/new/",
            "/medication-entry/edit/999999/",
            "/medication-entry/delete/999999/",
        ):
            with self.subTest(url=url):
                self.client.get(url)
                self.assertTrue(AuditLog.objects.filter(path=url).exists())

    def test_post_is_audited_with_method(self):
        self.client.post("/medication-entry/delete/999999/")
        self.assertTrue(
            AuditLog.objects.filter(
                path="/medication-entry/delete/999999/", action="POST"
            ).exists()
        )

    def test_exempt_list_is_only_public_pages(self):
        from ..middleware import AUDIT_EXEMPT_URL_NAMES

        self.assertEqual(AUDIT_EXEMPT_URL_NAMES, {"home", "about"})

    def test_anonymous_requests_are_not_logged(self):
        self.client.logout()
        self.client.get("/patients/")
        self.assertFalse(AuditLog.objects.exists())

    def test_non_registry_pages_are_not_logged(self):
        self.client.get("/accounts/login/")
        self.assertFalse(AuditLog.objects.exists())

    def test_admin_pages_for_registry_models_are_audited(self):
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save()
        self.client.get("/admin/registryform/medicationentry/")
        self.client.get("/admin/registryform/patient/")
        self.client.get("/admin/")
        paths = set(AuditLog.objects.values_list("path", flat=True))
        self.assertIn("/admin/registryform/medicationentry/", paths)
        self.assertIn("/admin/registryform/patient/", paths)
        self.assertNotIn("/admin/", paths)
