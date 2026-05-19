---
description: Add list, create, edit, and delete views for a model that already exists in registryform/models.py. Generates ModelForm, class-based views (LoginRequiredMixin + SuccessMessageMixin), URL patterns following project naming conventions, Bootstrap templates, and tests.
when_to_use: Use when a model exists but has no user-facing pages, or when asked to "add views for", "add CRUD for", "expose [Model] in the UI", or "create pages for [Model]". If the model does not yet exist, use add-model instead.
allowed-tools: Bash, Read, Edit, Write
effort: high
---

# Add View to Existing Model

Add one or more views (list, create, edit, delete) for a model that already exists in `registryform/models.py`.

## Steps

### 1. Form (`registryform/forms.py`)
If no `ModelForm` exists for the model yet, add one:
```python
class <Model>Form(forms.ModelForm):
    class Meta:
        model = <Model>
        fields = ['field1', 'field2']
        widgets = {
            'field1': forms.TextInput(attrs={'class': 'form-control'}),
            'field2': forms.Textarea(attrs={'class': 'form-control'}),
        }
```

### 2. Views (`registryform/views.py`)

**List:**
```python
class <Model>ListView(LoginRequiredMixin, ListView):
    model = <Model>
    template_name = 'registryform/list_<model>s.html'
    context_object_name = '<model>_list'
```

**Create:**
```python
class <Model>CreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = <Model>
    form_class = <Model>Form
    template_name = 'registryform/<model>_form.html'
    success_url = reverse_lazy('<model>_list')
    success_message = '<Model> created successfully.'
```

**Edit:**
```python
class <Model>UpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    model = <Model>
    form_class = <Model>Form
    template_name = 'registryform/<model>_form.html'
    success_url = reverse_lazy('<model>_list')
    success_message = '<Model> updated successfully.'
```

**Delete:**
```python
class <Model>DeleteView(LoginRequiredMixin, DeleteView):
    model = <Model>
    template_name = 'registryform/confirm_delete.html'
    success_url = reverse_lazy('<model>_list')
```

Add `PatientDatalistMixin` before `LoginRequiredMixin` on any view whose template needs patient autocomplete.

### 3. URLs (`registryform/urls.py`)
```python
path('<model>/new/',             <Model>CreateView.as_view(), name='<model>_new'),
path('<model>s/',                <Model>ListView.as_view(),   name='<model>_list'),
path('<model>/edit/<int:pk>/',   <Model>UpdateView.as_view(), name='<model>_edit'),
path('<model>/delete/<int:pk>/', <Model>DeleteView.as_view(), name='<model>_delete'),
```

### 4. Templates (`registryform/templates/registryform/`)

**`<model>_form.html`** — create + edit share this template:
```html
{% extends "base.html" %}
{% block content %}
<h2>{% if form.instance.pk %}Edit{% else %}New{% endif %} <Model></h2>
<form method="post">
  {% csrf_token %}
  {{ form.as_p }}
  <button type="submit" class="btn btn-primary">Save</button>
  <a href="{% url '<model>_list' %}" class="btn btn-secondary">Cancel</a>
</form>
{% endblock %}
```

**`list_<model>s.html`**:
```html
{% extends "base.html" %}
{% block content %}
<h2><Model> List</h2>
<a href="{% url '<model>_new' %}" class="btn btn-primary mb-3">Add <Model></a>
<table class="table table-striped">
  <thead><tr><th>Field</th><th>Actions</th></tr></thead>
  <tbody>
  {% for obj in <model>_list %}
    <tr>
      <td>{{ obj }}</td>
      <td>
        <a href="{% url '<model>_edit' obj.pk %}">Edit</a>
        <a href="{% url '<model>_delete' obj.pk %}">Delete</a>
      </td>
    </tr>
  {% empty %}
    <tr><td colspan="2">No records.</td></tr>
  {% endfor %}
  </tbody>
</table>
{% endblock %}
```

### 5. Tests (`registryform/tests.py`)
```python
class <Model>ViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='testuser', password='pass')

    def test_list_requires_login(self):
        response = self.client.get(reverse('<model>_list'))
        self.assertRedirects(response, f'/accounts/login/?next=/...')

    def test_list_authenticated(self):
        self.client.login(username='testuser', password='pass')
        response = self.client.get(reverse('<model>_list'))
        self.assertEqual(response.status_code, 200)

    def test_create(self):
        self.client.login(username='testuser', password='pass')
        response = self.client.post(reverse('<model>_new'), {...})
        self.assertRedirects(response, reverse('<model>_list'))
        self.assertEqual(<Model>.objects.count(), 1)
```

### 6. Run tests
```bash
cd /home/user/cardiologydesk/cardiologydesk && python manage.py test registryform
```

## Checklist
- [ ] `LoginRequiredMixin` on every view.
- [ ] `{% csrf_token %}` in every POST form.
- [ ] Named URLs match the `<model>_new / _list / _edit / _delete` pattern.
- [ ] PHI fields use encrypted field types (if applicable).
- [ ] Tests cover unauthenticated redirect + CRUD.
