/* ES5 only: this runs in Safari 9. Text is set with textContent, never as HTML. */
(function () {
  'use strict';
  var REFRESH = 30 * 1000;
  var RELOAD = 6 * 60 * 60 * 1000; /* frees memory on old iPads */
  var MAX_LISTS = 4;
  var IDLE = 60 * 1000;
  var started = new Date().getTime();
  var touched = 0;
  var shown = {};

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

  /* iOS hides scroll bars: fade the bottom edge while there is more below. */
  function markMore(box) {
    var more = box.scrollHeight - box.scrollTop - box.clientHeight > 4;
    var card = box.parentNode;
    card.className = card.className.replace(' has-more', '') + (more ? ' has-more' : '');
  }

  function watchScroll(box) {
    box.addEventListener('scroll', function () { markMore(box); });
  }

  function scrollBoxes() {
    return [byId('days')].concat([].slice.call(document.querySelectorAll('.tasks')));
  }

  /* Safari 9 can report a page taller than the visible area: use the real height. */
  function resize() {
    document.body.style.height = window.innerHeight + 'px';
    window.scrollTo(0, 0);
    scrollBoxes().forEach(markMore);
  }

  /* Back to the top when nobody is using the screen. */
  function rewind() {
    if (new Date().getTime() - touched < IDLE) { return; }
    scrollBoxes().forEach(function (box) { box.scrollTop = 0; markMore(box); });
  }

  /* Redraw only what changed, so that a refresh does not move the scroll. */
  function update(name, value, render) {
    var text = JSON.stringify(value);
    if (shown[name] === text) { return; }
    render(value);
    shown[name] = text;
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
    markMore(box);
  }

  /* One group per iPhone list, in alphabetical order so that cards stay in place.
     The screen has room for four cards: further lists share the last one. */
  function groupByList(items) {
    var names = [];
    var groups = [];
    items.forEach(function (item) {
      var name = item.list || 'Rappels';
      if (names.indexOf(name) === -1) { names.push(name); }
    });
    names.sort(function (a, b) { return a.localeCompare(b); });
    names.forEach(function (name, index) {
      var shared = names.length > MAX_LISTS && index >= MAX_LISTS - 1;
      if (!shared || index === MAX_LISTS - 1) {
        groups.push({ name: shared ? 'Autres' : name, items: [] });
      }
    });
    items.forEach(function (item) {
      var index = names.indexOf(item.list || 'Rappels');
      groups[Math.min(index, groups.length - 1)].items.push(item);
    });
    return groups.length ? groups : [{ name: 'Rappels', items: [] }];
  }

  function drawReminders(items) {
    var box = clear('lists');
    var groups = groupByList(items);
    box.className = 'lists' + groups.length;
    groups.forEach(function (group, index) {
      var card = add(box, 'panel list list' + index);
      var head = add(card, 'list-head');
      var tasks = add(card, 'tasks');
      add(head, 'list-count', group.items.length);
      add(head, 'list-name', group.name);
      if (!group.items.length) { add(tasks, 'empty', 'Rien à faire'); }
      group.items.forEach(function (item) {
        var row = add(tasks, 'task' + (item.late ? ' late' : ''));
        add(row, 'task-title', item.title);
        add(row, 'task-due', item.due);
      });
      watchScroll(tasks);
      markMore(tasks);
    });
  }

  function drawWeather(weather) {
    var box = clear('forecast');
    if (!weather) {
      byId('now').textContent = '';
      add(box, 'empty', 'Météo indisponible');
      return;
    }
    byId('now').textContent = '';
    add(byId('now'), 'now-temp', weather.icon + ' ' + weather.temperature + '°');
    add(byId('now'), 'now-text', weather.text);
    weather.days.forEach(function (day) {
      var cell = add(box, 'forecast-day');
      add(cell, 'forecast-label', day.label);
      add(cell, 'forecast-icon', day.icon);
      add(cell, 'forecast-temp', day.max + '°');
      add(cell, 'forecast-min', day.min + '°');
      add(cell, 'forecast-rain', day.rain === null ? '' : day.rain + ' %');
    });
  }

  function draw(state) {
    document.body.className = state.night ? 'night' : '';
    byId('clock').textContent = state.time;
    byId('date').textContent = state.date;
    update('days', state.days, drawDays);
    update('reminders', state.reminders, drawReminders);
    rewind();
    drawWeather(state.weather);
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

  document.addEventListener('touchstart', function () { touched = new Date().getTime(); });
  window.addEventListener('resize', resize);
  window.addEventListener('orientationchange', resize);
  watchScroll(byId('days'));
  resize();
  refresh();
  window.setInterval(refresh, REFRESH);
}());
