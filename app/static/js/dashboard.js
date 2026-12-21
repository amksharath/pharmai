(function () {
  'use strict';

  function $(id) { return document.getElementById(id); }

  // ---- menu (grouped menu on the left; each module fills its own group) ----
  function renderMenu(groups) {
    var host = $('menu');
    host.textContent = '';
    groups.forEach(function (g) {
      var box = document.createElement('div');
      box.className = 'menu-group';
      var head = document.createElement('button');
      head.type = 'button';
      head.className = 'menu-head';
      head.textContent = g.title;
      var list = document.createElement('div');
      list.className = 'menu-items';
      if (!g.items.length) {
        var none = document.createElement('div');
        none.className = 'menu-empty';
        none.textContent = 'No programs yet';
        list.appendChild(none);
      }
      g.items.forEach(function (it) {
        var a = document.createElement('a');
        a.className = 'menu-item';
        a.href = it.url;
        a.textContent = it.name;
        list.appendChild(a);
      });
      head.addEventListener('click', function () { box.classList.toggle('closed'); });
      box.appendChild(head);
      box.appendChild(list);
      host.appendChild(box);
    });
  }

  window.api.get('/api/menu').then(function (r) {
    if (r.ok) { renderMenu(r.menu); } else { $('menu').textContent = 'Menu unavailable.'; }
  });

  $('nav-toggle').addEventListener('click', function () {
    document.body.classList.toggle('nav-hidden');
  });

  // ---- log out ----
  $('logout').addEventListener('click', function () {
    window.api.post('/api/auth/logout').then(function () { window.location.href = '/login'; });
  });

  // ---- change password ----
  var dlg = $('pw-dialog'), pmsg = $('pw-msg');
  function pshow(t) { pmsg.textContent = t; pmsg.hidden = !t; }
  function opened() {
    ['pw-old', 'pw-new', 'pw-new2'].forEach(function (i) { $(i).value = ''; });
    pshow('');
    if (dlg.showModal) { dlg.showModal(); } else { dlg.setAttribute('open', ''); }
  }
  function closed() { if (dlg.close) { dlg.close(); } else { dlg.removeAttribute('open'); } }
  $('pw-open').addEventListener('click', opened);
  $('pw-cancel').addEventListener('click', closed);
  $('pw-form').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var a = $('pw-old').value, b = $('pw-new').value, c = $('pw-new2').value;
    if (!a || !b) { pshow('Fill in all the fields.'); return; }
    if (b !== c) { pshow('The two new passwords differ.'); return; }
    window.api.post('/api/auth/change-password', { old_password: a, new_password: b })
      .then(function (r) {
        if (r.ok) { closed(); window.alert('Password changed.'); } else { pshow(r.error || 'Failed.'); }
      });
  });
})();
