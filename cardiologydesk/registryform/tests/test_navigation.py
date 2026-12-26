from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import TestCase
from django.utils import timezone

from ..models import (
    Admission,
    Bed,
    Bill,
    ConsultationCode,
    Patient,
    Room,
    Visit,
)


class SiteMenuTests(TestCase):
    """Site menu (#58): links per login state and active-page highlighting."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="menuuser", email="menu@example.com", password="pw"
        )

    def test_anonymous_menu_has_no_registry_links(self):
        response = self.client.get("/")
        self.assertContains(response, 'data-cd-menu-trigger')
        self.assertContains(response, 'href="/about/"')
        self.assertNotContains(response, 'href="/patients/"')
        self.assertNotContains(response, 'href="/visit/new/"')
        self.assertContains(response, 'href="/accounts/login/"')

    def test_favicon_is_available_on_public_and_authenticated_pages(self):
        icon = "images/favicon.svg"
        self.assertIsNotNone(finders.find(icon))
        link = f'<link rel="icon" type="image/svg+xml" href="{static(icon)}">'
        self.assertContains(self.client.get("/"), link, html=True)
        self.client.force_login(self.user)
        self.assertContains(self.client.get("/desk/"), link, html=True)

    def test_signed_in_menu_lists_sections_and_quick_actions(self):
        self.client.force_login(self.user)
        response = self.client.get("/desk/")
        for url in (
            "/visits/today/", "/schedule/", "/patients/", "/visits/", "/admissions/",
            "/bills/", "/bills/report/", "/patient/new/", "/visit/new/",
            "/admission/new/", "/bill/new/", "/measurement/new/",
        ):
            with self.subTest(url=url):
                self.assertContains(response, f'href="{url}"')
        self.assertContains(response, "Signed in as")

    def test_current_page_is_marked(self):
        self.client.force_login(self.user)
        response = self.client.get("/desk/")
        self.assertRegex(
            response.content.decode(),
            r'class="cd-menu-item active" href="/desk/" aria-current="page"',
        )

    def test_section_is_marked_for_pages_inside_it(self):
        self.client.force_login(self.user)
        response = self.client.get("/bills/")
        self.assertEqual(response.context["nav"], {"url_name": "bill_list", "section": "registry"})
        self.assertRegex(
            response.content.decode(),
            r'class="cd-menu-item active"[^>]*aria-controls="cd-sub-registry"',
        )

    def test_follow_up_recalls_are_in_active_schedule_submenu(self):
        self.client.force_login(self.user)
        response = self.client.get("/desk/follow-ups/")
        self.assertEqual(response.context["nav"]["section"], "schedule")
        content = response.content.decode()
        self.assertRegex(
            content,
            r'class="cd-menu-item active"[^>]*aria-controls="cd-sub-schedule"',
        )
        submenu = content.split('id="cd-sub-schedule"', 1)[1].split('</div>', 1)[0]
        self.assertIn('href="/visits/today/"', submenu)
        self.assertIn('href="/schedule/"', submenu)
        self.assertIn('href="/desk/follow-ups/" aria-current="page"', submenu)

    def test_language_switch_returns_to_the_same_page(self):
        self.client.force_login(self.user)
        response = self.client.get("/bills/?status=unpaid")
        self.assertContains(response, 'name="next" value="/bills/?status=unpaid"')


class RowActionMenuTests(TestCase):
    """Row actions live in a "⋯" menu per table row."""

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="rowmenu", email="rowmenu@example.com", password="pw"
        )
        self.client.force_login(self.user)
        self.patient = Patient.objects.create(first_name="Ana", last_name="Radu")
        self.room = Room.objects.create(name="Cab 1", room_type="examination")
        now = timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0)
        self.visit = Visit.objects.create(
            patient=self.patient, room=self.room, start_time=now, duration=30
        )

    def test_patient_list_menu_links(self):
        response = self.client.get("/patients/")
        self.assertContains(response, 'aria-label="Actions for Ana Radu"')
        for url in (
            f"/patient/{self.patient.pk}/",
            f"/patient/edit/{self.patient.pk}/",
            f"/visit/new/?patient={self.patient.pk}",
            f"/admission/new/?patient={self.patient.pk}",
            f"/patient/{self.patient.pk}/measurements/",
            f"/patient/{self.patient.pk}/medication-plan/",
            f"/patient/{self.patient.pk}/bills/",
        ):
            with self.subTest(url=url):
                self.assertContains(response, f'href="{url}"')

    def test_visit_list_menu_offers_billing(self):
        response = self.client.get("/visits/")
        self.assertContains(response, f'href="/bill/new/?visit={self.visit.pk}"')
        self.assertContains(response, f'href="/bills/?visit={self.visit.pk}"')

    def test_admission_list_has_no_delete(self):
        ward = Room.objects.create(name="Ward A", room_type="ward")
        bed = Bed.objects.create(label="A1", room=ward)
        admission = Admission.objects.create(
            patient=self.patient, bed=bed, admission_date=timezone.now() + timedelta(days=2)
        )
        response = self.client.get("/admissions/")
        self.assertContains(response, f'href="/bill/new/?admission={admission.pk}"')
        self.assertNotContains(response, "/admission/delete/")

    def test_today_keeps_next_step_as_button_and_rest_in_menu(self):
        response = self.client.get("/visits/today/")
        html = response.content.decode()
        button, menu = html.split('class="dropdown cd-row-menu"', 1)
        self.assertIn(">Check in</button>", button)
        self.assertIn("Cancel visit", menu)
        self.assertIn("No-show", menu)
        self.assertLess(menu.index("No-show"), menu.index("Cancel visit"))

    def test_cancelled_bill_has_no_menu(self):
        code = ConsultationCode.objects.create(code="C1", description="Consult", fixed_cost=Decimal("100"))
        bill = Bill.objects.create(patient=self.patient, visit=self.visit, consultation_code=code)
        bill.cancel()
        response = self.client.get("/bills/")
        self.assertNotContains(response, f"Actions for {bill.invoice_label}")
