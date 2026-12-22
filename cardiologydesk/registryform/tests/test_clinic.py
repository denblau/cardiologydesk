from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override

from ..models import ClinicProfile


class ClinicTests(TestCase):
    def test_invalid_admin_post_previews_saved_header(self):
        self.client.force_login(get_user_model().objects.create_superuser(username='admin'))
        clinic = ClinicProfile.objects.create(display_name='Clinic', tax_id='0012')
        url = reverse('admin:registryform_clinicprofile_change', args=[clinic.pk])
        response = self.client.post(url, {'display_name': '', 'tax_id': '9999'})
        self.assertIn('display_name', response.context['adminform'].form.errors)
        header = render_to_string('includes/clinic_header.html', {'clinic': clinic})
        self.assertIn(header, response.content.decode())

    def test_singleton(self):
        ClinicProfile.objects.create(display_name='A')
        with self.assertRaises(IntegrityError), transaction.atomic():
            ClinicProfile.objects.create(display_name='B')

    @override('ro')
    def test_snapshot(self):
        template = 'includes/clinic_header.html'
        self.assertIn('Configurați', render_to_string(template, ClinicProfile.header_context()))
        address = 'Șoseaua ' * 100
        clinic = ClinicProfile.objects.create(display_name='Iași', tax_id='0012', practice_address=address)
        snapshot = ClinicProfile.header_context()
        clinic.display_name = 'București'
        clinic.save()
        self.assertEqual(clinic.history.count(), 2)
        html = render_to_string(template, snapshot)
        self.assertIn('Iași', html)
        self.assertIn(address, html)
        self.assertIn('0012', html)
        self.assertNotIn('Telefon', html)
        self.assertIn('București', render_to_string(template, ClinicProfile.header_context()))
