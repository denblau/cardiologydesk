(function() {
  var search = document.getElementById('patient-search');
  if (!search) { return; }
  var hidden = document.getElementById(search.dataset.hiddenId);
  var opts = document.querySelectorAll('#patient-list option');
  if (hidden.value) {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].dataset.pk === hidden.value) { search.value = opts[i].value; break; }
    }
  }
  function setPatient(pk) {
    if (hidden.value === pk) { return; }
    hidden.value = pk;
    // Let other scripts react to the choice (e.g. bill-form.js reloads).
    hidden.dispatchEvent(new Event('change', { bubbles: true }));
  }
  search.addEventListener('input', function() {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].value === this.value) { setPatient(opts[i].dataset.pk); return; }
    }
    setPatient('');
  });
})();
