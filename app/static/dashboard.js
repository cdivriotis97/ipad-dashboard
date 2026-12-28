/* ES5 only: this runs in Safari 9. Text is set with textContent, never as HTML. */
(function () {
  'use strict';
  var REFRESH = 30 * 1000;
  var RELOAD = 6 * 60 * 60 * 1000; /* frees memory on old iPads */
  var started = new Date().getTime();

  function byId(id) { return document.getElementById(id); }

  function add(parent, className, text) {
    var node = document.createElement('div');
    node.className = className;
    if (text !== undefined && text !== null) { node.textContent = text; }
    parent.appendChild(node);
    return node;
  }

  function clear(id) {
    var node = byId(id);
    while (node.firstChild) { node.removeChild(node.firstChild); }
    return node;
  }

  /* Drop the rows that do not fit, and say how many are hidden. */
  function fit(box, selector) {
    var rows = box.querySelectorAll(selector);
    var hidden = 0;
    var more;
    var i;
    if (box.scrollHeight <= box.clientHeight) { return; }
    more = add(box, 'more', '+ 0');
    for (i = rows.length - 1; i > 0 && box.scrollHeight > box.clientHeight; i -= 1) {
      var parent = rows[i].parentNode;
      parent.removeChild(rows[i]);
      hidden += 1;
      if (parent !== box && !parent.querySelector(selector)) {
        parent.parentNode.removeChild(parent);
      }
      more.textContent = '+ ' + hidden + (hidden > 1 ? ' autres' : ' autre');
    }
  }

  function drawDays(days) {
    var box = clear('days');
    days.forEach(function (day) {
      var group = add(box, 'day');
      add(group, 'day-name', day.label);
      if (!day.events.length) { add(group, 'empty', 'Rien de prévu'); }
      day.events.forEach(function (event) {
        var row = add(group, 'event color' + event.color);
        add(row, 'event-time', event.time);
        add(row, 'event-title', event.title);
      });
    });
    fit(box, '.event');
  }

  function drawReminders(items) {
    var box = clear('tasks');
    if (!items.length) { add(box, 'empty', 'Rien à faire'); }
    items.forEach(function (item) {
      var row = add(box, 'task' + (item.late ? ' late' : ''));
      add(row, 'task-due', item.due);
      add(row, 'task-title', item.title);
    });
    fit(box, '.task');
  }

  function drawWeather(weather) {
    var box = clear('forecast');
    if (!weather) {
      byId('now').textContent = '';
      add(box, 'empty', 'Météo indisponible');
      return;
    }
    byId('now').textContent = weather.icon + ' ' + weather.temperature + '° ' + weather.text;
    weather.days.forEach(function (day) {
      var cell = add(box, 'forecast-day');
      add(cell, 'forecast-label', day.label);
      add(cell, 'forecast-icon', day.icon);
      add(cell, 'forecast-temp', day.max + '° / ' + day.min + '°');
      add(cell, 'forecast-rain', day.rain === null ? '' : day.rain + ' % pluie');
    });
  }

  function drawServer(server) {
    var box = clear('status');
    [['CPU', server.cpu], ['RAM', server.memory], ['Disque', server.disk]].forEach(function (item) {
      var cell = add(box, 'gauge' + (item[1] >= 90 ? ' late' : ''));
      add(cell, 'gauge-label', item[0]);
      add(cell, 'gauge-value', item[1] + ' %');
    });
    var up = add(box, 'gauge');
    add(up, 'gauge-label', 'Actif');
    add(up, 'gauge-value', server.uptime);
  }

  function draw(state) {
    document.body.className = state.night ? 'night' : '';
    byId('clock').textContent = state.time;
    byId('date').textContent = state.date;
    drawDays(state.days);
    drawReminders(state.reminders);
    drawWeather(state.weather);
    drawServer(state.server);
    byId('foot').className = state.stale ? 'late' : '';
    byId('foot').textContent = state.received
      ? 'iPhone : ' + state.received + (state.stale ? ' (données anciennes)' : '')
      : 'Aucune donnée reçue de l’iPhone';
  }

  function offline() {
    byId('foot').className = 'late';
    byId('foot').textContent = 'Serveur injoignable, nouvel essai dans 30 s';
  }

  function refresh() {
    var request = new XMLHttpRequest();
    request.open('GET', '/api/state');
    request.timeout = 15000;
    request.onload = function () {
      if (request.status === 401) { window.location.reload(); return; }
      if (request.status !== 200) { offline(); return; }
      /* Reload only when the server answers, so an outage never leaves a blank page. */
      if (new Date().getTime() - started > RELOAD) { window.location.reload(); return; }
      draw(JSON.parse(request.responseText));
    };
    request.onerror = offline;
    request.ontimeout = offline;
    request.send();
  }

  refresh();
  window.setInterval(refresh, REFRESH);
}());
