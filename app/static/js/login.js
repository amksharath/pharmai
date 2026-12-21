(function () {
  'use strict';
  var form = document.getElementById('login-form');
  var msg = document.getElementById('msg');
  var go = document.getElementById('go');

  function show(text) {
    msg.textContent = text;
    msg.hidden = !text;
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    show('');
    var code = document.getElementById('user_code').value.trim();
    var pw = document.getElementById('password').value;
    if (!code || !pw) { show('Enter the user code and password.'); return; }
    go.disabled = true;
    window.api.post('/api/auth/login', { user_code: code, password: pw })
      .then(function (r) {
        if (r.ok) { window.location.href = '/dashboard'; return; }
        show(r.error || 'Login failed.');
        document.getElementById('password').value = '';
        document.getElementById('password').focus();
      })
      .catch(function () { show('Cannot reach the server.'); })
      .then(function () { go.disabled = false; });
  });
})();
