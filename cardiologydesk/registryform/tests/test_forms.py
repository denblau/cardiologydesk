import re
from datetime import datetime

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import TestCase
from django.utils import timezone

from ..form_mixins import FormControlMixin
from ..forms import AdmissionForm, ClinicalMeasurementForm, PatientForm, VisitForm
from ..models import (
    Doctor,
    MedicationPlan,
    Patient,
    Room,
    Visit,
)


class SaveRedirectAndMessageTest(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        self.user = User.objects.create_user(username="clinician", password="pass1234")
        self.client.login(username="clinician", password="pass1234")

    def test_patient_create_redirects_to_patient_page_with_success_message(self):
        response = self.client.post(
            "/patient/new/",
            {
                "first_name": "Anna",
                "last_name": "Blue",
                "medical_history": "No known conditions",
                "date_of_birth": "1990-01-01",
            },
            follow=True,
        )

        patient = Patient.objects.get(last_name="Blue")
        self.assertRedirects(response, f"/patient/{patient.pk}/")
        self.assertContains(response, "Patient saved successfully.")

    def test_patient_edit_redirects_to_patient_page_with_success_message(self):
        patient = Patient.objects.create(
            first_name="Lina",
            last_name="Gray",
            medical_history="Initial",
            date_of_birth="1985-05-05",
        )

        response = self.client.post(
            f"/patient/edit/{patient.pk}/",
            {
                "first_name": "Lina",
                "last_name": "Green",
                "medical_history": "Updated",
                "date_of_birth": "1985-05-05",
            },
            follow=True,
        )

        self.assertRedirects(response, f"/patient/{patient.pk}/")
        self.assertContains(response, "Patient saved successfully.")

    def test_visit_create_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            first_name="Evan",
            last_name="White",
            medical_history="None",
            date_of_birth="1988-09-09",
        )
        doctor = Doctor.objects.create(first_name="Maya", last_name="Stone")
        room = Room.objects.create(name="Exam Room A", room_type="examination")

        response = self.client.post(
            "/visit/new/",
            {
                "patient": patient.pk,
                "start_time": "2026-03-20T10:30",
                "duration": 30,
                "reason": "Routine follow-up",
                "doctor": doctor.pk,
                "room": room.pk,
            },
            follow=True,
        )

        self.assertRedirects(response, "/visits/")
        self.assertContains(response, "Visit saved successfully.")

    def test_visit_edit_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            first_name="Nora",
            last_name="Black",
            medical_history="Mild hypertension",
            date_of_birth="1979-12-12",
        )
        doctor = Doctor.objects.create(first_name="Iris", last_name="Shaw")
        room = Room.objects.create(name="Exam Room B", room_type="examination")
        visit = Visit.objects.create(
            patient=patient,
            start_time=datetime.fromisoformat("2026-03-20T09:00Z"),
            duration=20,
            reason="Initial note",
            doctor=doctor,
            room=room,
        )

        response = self.client.post(
            f"/visit/edit/{visit.pk}/",
            {
                "patient": patient.pk,
                "start_time": "2026-03-20T11:00",
                "duration": 45,
                "reason": "Updated note",
                "doctor": doctor.pk,
                "room": room.pk,
            },
            follow=True,
        )

        self.assertRedirects(response, "/visits/")
        self.assertContains(response, "Visit saved successfully.")

    def test_visit_edit_form_prefills_visit_datetime(self):
        patient = Patient.objects.create(
            first_name="Luca",
            last_name="Stone",
            medical_history="N/A",
            date_of_birth="1991-04-04",
        )
        doctor = Doctor.objects.create(first_name="Emma", last_name="Hill")
        room = Room.objects.create(name="Exam Room C", room_type="examination")
        visit = Visit.objects.create(
            patient=patient,
            start_time=datetime.fromisoformat("2026-03-20T09:00+02:00"),
            duration=20,
            reason="Initial note",
            doctor=doctor,
            room=room,
        )

        response = self.client.get(f"/visit/edit/{visit.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-03-20T09:00"')

    def test_patient_archive_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            first_name="Archive",
            last_name="Patient",
            medical_history="Initial",
            date_of_birth="1980-01-01",
        )

        response = self.client.post(
            f"/patient/archive/{patient.pk}/",
            follow=True,
        )

        self.assertRedirects(response, "/patients/")
        self.assertContains(response, "Archive Patient was archived.")
        patient.refresh_from_db()
        self.assertTrue(patient.is_archived)

    def test_visit_delete_redirects_to_list_with_success_message(self):
        patient = Patient.objects.create(
            first_name="Delete",
            last_name="Visit",
            medical_history="Initial",
            date_of_birth="1980-01-01",
        )
        doctor = Doctor.objects.create(first_name="Noah", last_name="Lake")
        room = Room.objects.create(name="Exam Room D", room_type="examination")
        visit = Visit.objects.create(
            patient=patient,
            start_time=datetime.fromisoformat("2026-03-20T09:00Z"),
            duration=20,
            reason="Delete me",
            doctor=doctor,
            room=room,
        )

        response = self.client.post(
            f"/visit/delete/{visit.pk}/",
            follow=True,
        )

        self.assertRedirects(response, "/visits/")
        self.assertContains(response, "Visit deleted successfully.")
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())


class FormFieldPartialTest(TestCase):
    """FormControlMixin widget classes and the includes/form_field.html partial."""

    class SampleForm(FormControlMixin, forms.Form):
        name = forms.CharField(help_text="Full name")
        heart_rate = forms.IntegerField(required=False)
        color = forms.ChoiceField(choices=[("r", "Red"), ("g", "Green")])
        consent = forms.BooleanField(required=False, label="Consent given")
        token = forms.CharField(widget=forms.HiddenInput(), required=False)

    def render(self, form, field_name, **extra):
        context = {"field": form[field_name], **extra}
        return render_to_string("includes/form_field.html", context)

    def test_widget_classes_by_type(self):
        form = self.SampleForm()
        self.assertEqual(form.fields["name"].widget.attrs["class"], "form-control")
        self.assertEqual(form.fields["color"].widget.attrs["class"], "form-select")
        self.assertEqual(form.fields["consent"].widget.attrs["class"], "form-check-input")
        self.assertNotIn("class", form.fields["token"].widget.attrs)

    def test_model_form_selects_use_form_select(self):
        form = VisitForm()
        self.assertIn("form-select", form.fields["doctor"].widget.attrs["class"])
        self.assertNotIn("form-control", form.fields["doctor"].widget.attrs["class"])

    def test_is_invalid_added_only_to_fields_with_errors(self):
        form = self.SampleForm(data={"name": "", "heart_rate": "fast", "color": "r"})
        self.assertFalse(form.is_valid())
        form.full_clean()  # re-validating must not duplicate the class
        self.assertEqual(form.fields["name"].widget.attrs["class"], "form-control is-invalid")
        self.assertIn("is-invalid", form.fields["heart_rate"].widget.attrs["class"])
        self.assertNotIn("is-invalid", form.fields["color"].widget.attrs["class"])

    def test_classes_not_shared_between_form_instances(self):
        self.SampleForm(data={"name": ""}).is_valid()
        self.assertNotIn("is-invalid", self.SampleForm().fields["name"].widget.attrs["class"])

    def test_partial_renders_label_required_marker_and_help_text(self):
        html = self.render(self.SampleForm(), "name")
        self.assertIn('<label class="form-label" for="id_name">', html)
        self.assertIn('aria-hidden="true">*</span>', html)
        self.assertIn('<div class="form-text" id="id_name_helptext">Full name</div>', html)
        self.assertIn('aria-describedby="id_name_helptext"', html)

    def test_partial_renders_error_under_field(self):
        form = self.SampleForm(data={"name": "", "color": "r"})
        form.is_valid()
        html = self.render(form, "name")
        self.assertIn('class="form-control is-invalid"', html)
        self.assertIn('<div class="invalid-feedback d-block">This field is required.</div>', html)
        self.assertLess(html.index('id="id_name"'), html.index("invalid-feedback"))

    def test_partial_renders_suffix_in_input_group(self):
        html = self.render(self.SampleForm(), "heart_rate", suffix="bpm")
        self.assertIn('<div class="input-group has-validation">', html)
        self.assertIn('<span class="input-group-text">bpm</span>', html)
        self.assertNotIn('aria-hidden="true">*</span>', html)  # optional field

    def test_partial_renders_checkbox_as_form_check(self):
        html = self.render(self.SampleForm(), "consent")
        self.assertIn('<div class="form-check">', html)
        self.assertIn('<label class="form-check-label" for="id_consent">Consent given</label>', html)

    def test_partial_renders_hidden_field_bare(self):
        html = self.render(self.SampleForm(), "token").strip()
        self.assertTrue(html.startswith('<input type="hidden"'))
        self.assertNotIn("mb-3", html)

    def test_partial_wrapper_class(self):
        html = self.render(self.SampleForm(), "name", wrapper_class="col-md-6")
        self.assertIn('<div class="mb-3 col-md-6">', html)


class FormTemplatesRenderTest(TestCase):
    """Form pages render fields via the Bootstrap partials (#54)."""

    def setUp(self):
        User = get_user_model()
        User.objects.create_user(username="styler", password="pass1234")
        self.client.login(username="styler", password="pass1234")
        self.patient = Patient.objects.create(
            first_name="Fay", last_name="Form", date_of_birth=None
        )

    def test_no_template_uses_as_p(self):
        from pathlib import Path

        from django.conf import settings

        offenders = [
            str(path.relative_to(settings.BASE_DIR))
            for path in Path(settings.BASE_DIR).rglob("templates/**/*.html")
            if re.search(r"\.as_(p|table|ul)\b", path.read_text())
        ]
        self.assertEqual(offenders, [])

    def test_visit_form_shows_field_errors_under_fields(self):
        response = self.client.post("/visit/new/", {"duration": "abc"})
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        # Patient search input is flagged and its error follows it.
        self.assertRegex(html, r'id="patient-search"[^>]*class="form-control is-invalid"')
        duration_input = html.index('id="id_duration"')
        self.assertIn("is-invalid", html[html.rindex("<input", 0, duration_input):duration_input + 40])
        self.assertIn("invalid-feedback d-block", html[duration_input:duration_input + 400])

    def test_measurement_form_uses_partial(self):
        response = self.client.get("/measurement/new/", {"patient": self.patient.pk})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<div class="mb-3 col-md-3">')
        self.assertContains(response, '<label class="form-label" for="id_systolic_bp">')

    def test_every_form_field_is_rendered(self):
        """Templates that lay fields out explicitly must not drop any field."""
        from ..forms import (
            BillForm,
            DiagnosisForm,
            MedicationEntryForm,
            VisitNoteForm,
            VisitVitalsForm,
        )

        plan = MedicationPlan.objects.create(patient=self.patient)
        room = Room.objects.create(name="Guard room", room_type=Room.RoomType.EXAMINATION)
        visit = Visit.objects.create(
            patient=self.patient, room=room, start_time=timezone.now(), duration=30
        )
        notes_url = f"/visit/{visit.pk}/notes/"
        pages = [
            ("/patient/new/", PatientForm),
            ("/visit/new/", VisitForm),
            ("/admission/new/", AdmissionForm),
            ("/bill/new/", BillForm),
            (f"/measurement/new/?patient={self.patient.pk}", ClinicalMeasurementForm),
            (f"/medication-entry/new/?plan={plan.pk}", MedicationEntryForm),
            (f"/patient/{self.patient.pk}/diagnoses/new/", DiagnosisForm),
            (notes_url, VisitNoteForm),
            (notes_url, VisitVitalsForm),
        ]
        for url, form_class in pages:
            with self.subTest(url=url, form=form_class.__name__):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                prefix = f"{form_class.prefix}-" if form_class.prefix else ""
                for name in form_class.base_fields:
                    self.assertContains(response, f'name="{prefix}{name}"', count=1)

    def test_patient_edit_page_sizes_fields(self):
        response = self.client.get(f"/patient/edit/{self.patient.pk}/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        expected = {
            "first_name": "col-md-6",
            "last_name": "col-md-6",
            "cnp": "col-md-4",
            "date_of_birth": "col-md-4",
            "sex": "col-md-4",
            "phone": "col-md-4",
            "email": "col-md-8",
            "emergency_contact_name": "col-md-8",
            "emergency_contact_phone": "col-md-4",
            "insurance_house": "col-md-4",
            "private_insurer": "col-md-5",
        }
        for name in ("emergency_contact_name", "insurance_house", "private_insurer"):
            self.assertRegex(html, rf'<input[^>]*id="id_{name}"')
        for name, col in expected.items():
            with self.subTest(field=name):
                label = html.index(f'for="id_{name}"')
                wrapper = html[html.rindex('<div class="mb-3', 0, label):label]
                self.assertIn(col, wrapper)

    def test_bill_form_selects_use_form_select(self):
        response = self.client.get("/bill/new/")
        self.assertContains(response, 'class="form-select"')


class FormUnitSuffixTest(TestCase):
    """Units render as input-group add-ons from the form's field_suffixes (#54)."""

    def setUp(self):
        User = get_user_model()
        User.objects.create_user(username="units", password="pass1234")
        self.client.login(username="units", password="pass1234")
        self.patient = Patient.objects.create(
            first_name="Uma", last_name="Unit", date_of_birth=None
        )

    @staticmethod
    def _field_html(html, field_id):
        """The markup of one rendered form_field.html block."""
        start = html.rindex('<div class="mb-3', 0, html.index(f'id="{field_id}"'))
        end = html.find('<div class="mb-3', start + 1)
        return html[start:end if end != -1 else None]

    def test_measurement_units_are_suffixes_not_labels(self):
        response = self.client.get("/measurement/new/", {"patient": self.patient.pk})
        html = response.content.decode()
        systolic = self._field_html(html, "id_systolic_bp")
        self.assertRegex(systolic, r'<label class="form-label" for="id_systolic_bp">\s*Systolic BP\s*</label>')
        self.assertIn('<span class="input-group-text">mmHg</span>', systolic)
        self.assertIn('<span class="input-group-text">bpm</span>', self._field_html(html, "id_heart_rate"))
        self.assertIn('<span class="input-group-text">kg/m²</span>', html)  # BMI display
        self.assertNotIn("input-group", self._field_html(html, "id_notes"))

    def test_duration_suffixes(self):
        visit_html = self.client.get("/visit/new/").content.decode()
        self.assertIn('<span class="input-group-text">min</span>', self._field_html(visit_html, "id_duration"))
        admission_html = self.client.get("/admission/new/").content.decode()
        self.assertIn('<span class="input-group-text">h</span>', self._field_html(admission_html, "id_duration"))

    def test_units_and_labels_translated_to_romanian(self):
        from django.utils import translation

        # LocaleMiddleware leaves the request language active on this thread;
        # reset it so later tests aren't rendered in Romanian.
        self.addCleanup(translation.deactivate)
        self.client.cookies["django_language"] = "ro"
        response = self.client.get("/measurement/new/", {"patient": self.patient.pk})
        self.assertContains(response, "TA sistolică")
        self.assertContains(response, '<span class="input-group-text">resp/min</span>')
        self.assertContains(response, "IMC")


class PatientFormWidgetTest(TestCase):

    def test_short_text_fields_are_single_line_inputs(self):
        form = PatientForm()
        for name in ('emergency_contact_name', 'insurance_house', 'private_insurer'):
            self.assertIsInstance(form.fields[name].widget, forms.TextInput, name)

    def test_long_text_fields_stay_textareas(self):
        form = PatientForm()
        for name in ('address', 'medical_history'):
            self.assertIsInstance(form.fields[name].widget, forms.Textarea, name)


class LocalTimeZoneDisplayTest(TestCase):
    """Times display in Europe/Bucharest (settings.TIME_ZONE), across DST."""

    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username="tzuser", password="pass1234")
        self.client.login(username="tzuser", password="pass1234")
        self.patient = Patient.objects.create(
            first_name="Tia", last_name="Zone", date_of_birth=None
        )
        self.other_patient = Patient.objects.create(
            first_name="Otto", last_name="Zone", date_of_birth=None
        )
        self.doctor = Doctor.objects.create(first_name="Dana", last_name="Clock")
        self.room = Room.objects.create(name="TZ Room", room_type="examination")

    def _visit(self, when, **kwargs):
        return Visit.objects.create(
            patient=kwargs.get("patient", self.patient),
            doctor=self.doctor,
            room=self.room,
            start_time=when,
            duration=30,
        )

    def test_str_uses_local_time_in_summer(self):
        # 07:00 UTC is 10:00 EEST (UTC+3).
        visit = self._visit(datetime.fromisoformat("2026-06-01T07:00Z"))
        self.assertIn("2026-06-01 10:00", str(visit))
        self.assertIn("(2026-06-01 10:00 to 10:30)", str(visit.encounter))

    def test_str_uses_local_time_in_winter(self):
        # 08:00 UTC is 10:00 EET (UTC+2).
        visit = self._visit(datetime.fromisoformat("2026-12-01T08:00Z"))
        self.assertIn("2026-12-01 10:00", str(visit))
        self.assertIn("(2026-12-01 10:00 to 10:30)", str(visit.encounter))

    def test_conflict_message_uses_local_time(self):
        self._visit(datetime.fromisoformat("2026-06-01T07:00Z"))
        clashing = Visit(
            patient=self.other_patient,
            doctor=self.doctor,
            room=self.room,
            start_time=datetime.fromisoformat("2026-06-01T07:15Z"),
            duration=30,
        )
        with self.assertRaises(ValidationError) as ctx:
            clashing.clean()
        self.assertIn("from 2026-06-01 10:00 to 10:30", str(ctx.exception))

    def test_events_feed_uses_local_wall_time(self):
        visit = self._visit(datetime.fromisoformat("2026-06-01T07:00Z"))
        response = self.client.get(
            "/schedule/events/",
            {"start": "2026-06-01T00:00:00", "end": "2026-06-02T00:00:00"},
        )
        data = response.json()
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["id"], f"encounter-{visit.encounter.pk}")
        self.assertEqual(data[0]["start"], "2026-06-01T10:00:00")
        self.assertEqual(data[0]["end"], "2026-06-01T10:30:00")

    def test_events_window_naive_bounds_are_local(self):
        # 22:30 UTC on May 31 is 01:30 local on June 1: inside the local day.
        self._visit(datetime.fromisoformat("2026-05-31T22:30Z"))
        response = self.client.get(
            "/schedule/events/",
            {"start": "2026-06-01T00:00:00", "end": "2026-06-02T00:00:00"},
        )
        self.assertEqual(len(response.json()), 1)

    def test_naive_prefill_is_local_time(self):
        response = self.client.get("/visit/new/", {"start_time": "2026-06-01T10:00"})
        self.assertContains(response, 'value="2026-06-01T10:00"')

    def test_invalid_query_datetime_is_ignored(self):
        response = self.client.get("/schedule/events/", {"start": "2026-13-45T99:00"})
        self.assertEqual(response.status_code, 200)
