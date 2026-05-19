# Naming Conventions

## URL patterns
| Action  | Pattern                          | Name               |
|---------|----------------------------------|--------------------|
| Create  | `/<resource>/new/`               | `<resource>_new`   |
| List    | `/<resource>s/`                  | `<resource>_list`  |
| Edit    | `/<resource>/edit/<int:pk>/`     | `<resource>_edit`  |
| Delete  | `/<resource>/delete/<int:pk>/`   | `<resource>_delete`|

## Template names
| Purpose        | File name                              |
|----------------|----------------------------------------|
| Create + Edit  | `registryform/<resource>_form.html`    |
| List           | `registryform/list_<resource>s.html`   |
| Delete confirm | `registryform/confirm_delete.html`     |

## View class names
`<Model>CreateView`, `<Model>UpdateView`, `<Model>ListView`, `<Model>DeleteView`

## Form class names
`<Model>Form`
