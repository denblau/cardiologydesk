function initPatientDatalist(searchId, hiddenId, datalistId) {
  var search = document.getElementById(searchId);
  var hidden = document.getElementById(hiddenId);
  var opts = document.querySelectorAll('#' + datalistId + ' option');
  if (!search || !hidden) { return; }
  if (hidden.value) {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].dataset.pk === hidden.value) { search.value = opts[i].value; break; }
    }
  }
  search.addEventListener('input', function() {
    for (var i = 0; i < opts.length; i++) {
      if (opts[i].value === this.value) { hidden.value = opts[i].dataset.pk; return; }
    }
    hidden.value = '';
  });
}
