(function () {
  var calendarEl = document.getElementById('schedule-calendar');
  if (!calendarEl || typeof FullCalendar === 'undefined') { return; }

  var eventsUrl = calendarEl.dataset.eventsUrl;
  var locale = calendarEl.dataset.locale || 'en';
  var initialDate = calendarEl.dataset.initialDate || null;
  var visitNewUrl = calendarEl.dataset.visitNewUrl || '';
  var admissionNewUrl = calendarEl.dataset.admissionNewUrl || '';

  var filterSelect = document.getElementById('resource-filter');
  var modalEl = document.getElementById('selectModal');
  var visitLink = document.getElementById('select-visit-link');
  var admissionLink = document.getElementById('select-admission-link');
  var slotLabel = document.getElementById('select-slot-label');

  // The calendar runs in UTC "floating" mode: the server sends and expects
  // wall-clock times in the clinic's time zone (settings.TIME_ZONE), so the
  // trailing "Z" FullCalendar adds must be dropped before sending dates back.
  var timeZone = calendarEl.dataset.timeZone || 'UTC';

  function wallTime(str) {
    return str.replace(/(Z|[+-]\d{2}:\d{2})$/, '');
  }

  function clinicNow() {
    // "sv-SE" formats as "YYYY-MM-DD HH:MM:SS", which is close to ISO.
    return new Date().toLocaleString('sv-SE', { timeZone: timeZone }).replace(' ', 'T');
  }

  function resourceParam() {
    var value = filterSelect ? filterSelect.value : '';
    return value ? '&resource=' + encodeURIComponent(value) : '';
  }

  var calendar = new FullCalendar.Calendar(calendarEl, {
    themeSystem: 'bootstrap5',
    locale: locale,
    // A 7-day grid is unreadable on phones, so start them on a single day.
    initialView: window.matchMedia('(max-width: 767.98px)').matches
      ? 'timeGridDay'
      : 'timeGridWeek',
    initialDate: initialDate || undefined,
    timeZone: 'UTC',
    now: clinicNow,
    slotMinTime: '08:00:00',
    slotMaxTime: '20:00:00',
    slotDuration: '00:30:00',
    // Admissions come as all-day bars; visits keep the time grid.
    allDaySlot: true,
    // The clinic uses 24-hour times and Monday-first weeks in every language.
    firstDay: 1,
    slotLabelFormat: { hour: '2-digit', minute: '2-digit', hour12: false },
    eventTimeFormat: { hour: '2-digit', minute: '2-digit', hour12: false },
    // A month name instead of "12/14", which reads differently across countries.
    dayHeaderFormat: { weekday: 'short', day: 'numeric', month: 'short' },
    selectable: true,
    selectMirror: true,
    nowIndicator: true,
    headerToolbar: {
      left: 'prev,next today',
      center: 'title',
      right: 'timeGridWeek,timeGridDay'
    },
    events: function (info, successCallback, failureCallback) {
      var url = eventsUrl +
        '?start=' + encodeURIComponent(wallTime(info.startStr)) +
        '&end=' + encodeURIComponent(wallTime(info.endStr)) +
        resourceParam();
      fetch(url)
        .then(function (response) {
          if (!response.ok) { throw new Error('request failed'); }
          return response.json();
        })
        .then(function (events) { successCallback(events); })
        .catch(function () { failureCallback(new Error('Failed to load events')); });
    },
    eventClick: function (info) {
      var editUrl = info.event.extendedProps.edit_url;
      if (editUrl) { window.location.href = editUrl; }
    },
    select: function (info) {
      if (!visitLink || !admissionLink) { return; }
      var startStr = wallTime(info.startStr);
      var diffMin = Math.round((info.end - info.start) / 60000);
      var visitMinutes = diffMin > 0 ? diffMin : 30;
      var admissionHours = Math.max(1, Math.round(diffMin / 60));

      // Pre-fill the doctor or room the calendar is filtered by.
      var filter = filterSelect ? filterSelect.value.split(':') : [];
      var resourceQuery = (filter[0] === 'doctor' || filter[0] === 'room') && filter[1]
        ? '&' + filter[0] + '=' + encodeURIComponent(filter[1])
        : '';
      visitLink.href = visitNewUrl +
        '?start_time=' + encodeURIComponent(startStr) +
        '&duration=' + visitMinutes + resourceQuery;
      admissionLink.href = admissionNewUrl +
        '?admission_date=' + encodeURIComponent(startStr) +
        '&duration=' + admissionHours;

      if (slotLabel) {
        slotLabel.textContent = info.start.toLocaleString(undefined, { timeZone: 'UTC' }) + ' - ' +
          info.end.toLocaleString(undefined, { timeZone: 'UTC' });
      }

      if (modalEl && typeof bootstrap !== 'undefined') {
        bootstrap.Modal.getOrCreateInstance(modalEl).show();
      }
    }
  });

  calendar.render();

  if (filterSelect) {
    filterSelect.addEventListener('change', function () {
      calendar.refetchEvents();
    });
  }
})();
