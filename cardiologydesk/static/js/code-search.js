// ICD-10 code picker (#61): sync the text box with the hidden code field.
(function () {
  var search = document.getElementById('code-search');
  if (!search) { return; }
  var hidden = document.getElementById(search.dataset.hiddenId);
  var opts = document.querySelectorAll('#code-list option');

  if (hidden.value) {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].dataset.pk === hidden.value) { search.value = opts[i].value; break; }
    }
  }
  search.addEventListener('input', function () {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].value === this.value) { hidden.value = opts[i].dataset.pk; return; }
    }
    hidden.value = '';
  });
})();
