(function() {
  var search = document.getElementById('patient-search');
  if (!search) { return; }
  var hidden = document.getElementById(search.dataset.hiddenId);
  var opts = document.querySelectorAll('#patient-list option');
  var alertBox = document.getElementById('patient-allergy-alert');

  function optionFor(pk) {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].dataset.pk === pk) { return opts[i]; }
    }
    return null;
  }

  // Show the chosen patient's allergies (#60), or hide the warning.
  function showAllergies() {
    if (!alertBox) { return; }
    var option = hidden.value ? optionFor(hidden.value) : null;
    var allergies = option ? option.dataset.allergies : '';
    alertBox.querySelector('[data-allergy-list]').textContent = allergies || '';
    alertBox.hidden = !allergies;
  }

  function setPatient(pk) {
    if (hidden.value === pk) { return; }
    hidden.value = pk;
    showAllergies();
    // Let other scripts react to the choice (e.g. bill-form.js reloads).
    hidden.dispatchEvent(new Event('change', { bubbles: true }));
  }

  if (hidden.value) {
    var current = optionFor(hidden.value);
    if (current) { search.value = current.value; }
  }
  showAllergies();

  search.addEventListener('input', function() {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].value === this.value) { setPatient(opts[i].dataset.pk); return; }
    }
    setPatient('');
  });
})();
