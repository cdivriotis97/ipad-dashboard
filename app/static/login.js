/* ES5 only: this runs in Safari 9. XHR keeps the home screen app full screen. */
(function () {
  'use strict';
  var error = document.getElementById('error');

  document.getElementById('login').addEventListener('submit', function (event) {
    var request = new XMLHttpRequest();
    event.preventDefault();
    error.textContent = '';
    request.open('POST', '/api/login');
    request.setRequestHeader('Content-Type', 'application/json');
    request.onload = function () {
      if (request.status === 200) {
        window.location.reload();
      } else if (request.status === 429) {
        error.textContent = 'Trop d’essais. Réessaie dans 15 minutes.';
      } else {
        error.textContent = 'Mot de passe incorrect.';
      }
    };
    request.onerror = function () {
      error.textContent = 'Serveur injoignable.';
    };
    request.send(JSON.stringify({ password: document.getElementById('password').value }));
  });
}());
