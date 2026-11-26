from django import forms

CHECK_WIDGETS = (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)
SELECT_WIDGETS = (forms.Select, forms.SelectMultiple)


class FormControlMixin:
    """Add Bootstrap 5 classes to widgets, and ``is-invalid`` to fields with errors.

    Pair with the ``includes/form_field.html`` template partial. Set
    ``field_suffixes = {"field_name": "unit"}`` on a form to render units as
    input-group add-ons after the input.
    """

    field_suffixes = {}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, suffix in self.field_suffixes.items():
            if name in self.fields:
                self.fields[name].suffix = suffix
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.HiddenInput):
                continue
            # RadioSelect/CheckboxSelectMultiple subclass Select, so check them first.
            if isinstance(widget, CHECK_WIDGETS):
                css_class = "form-check-input"
            elif isinstance(widget, SELECT_WIDGETS):
                css_class = "form-select"
            else:
                css_class = "form-control"
            self._add_widget_class(widget, css_class)

    def full_clean(self):
        super().full_clean()
        for name in self.errors:
            field = self.fields.get(name)
            if field is not None and not isinstance(field.widget, forms.HiddenInput):
                self._add_widget_class(field.widget, "is-invalid")

    @staticmethod
    def _add_widget_class(widget, css_class):
        classes = widget.attrs.get("class", "").split()
        if css_class not in classes:
            classes.append(css_class)
        widget.attrs["class"] = " ".join(classes)
