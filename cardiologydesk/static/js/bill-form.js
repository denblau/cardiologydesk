// Bill form (#review): the visit and admission lists only hold the chosen
// patient's encounters, so reload the page for the newly chosen patient.
(function () {
  var form = document.querySelector('form[data-reload-on-patient]');
  if (!form) { return; }
  var patient = form.querySelector('[name="patient"]');
  if (!patient) { return; }
  patient.addEventListener('change', function () {
    var url = new URL(window.location.href);
    url.searchParams.delete('visit');
    url.searchParams.delete('admission');
    if (patient.value) {
      url.searchParams.set('patient', patient.value);
    } else {
      url.searchParams.delete('patient');
    }
    window.location.assign(url.toString());
  });
})();
