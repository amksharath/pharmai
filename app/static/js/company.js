(function () {
  'use strict';

  var form = document.getElementById('co-form');
  var mode = form.getAttribute('data-mode');
  var FIELDS = ['code', 'name', 'short_name', 'address1', 'address2', 'city', 'state',
                'pincode', 'phone', 'email', 'gstin', 'pan', 'dl_no'];
  var msg = document.getElementById('co-msg');
  var saving = document.getElementById('co-save');
  var editingId = null;

  function el(name) { return document.getElementById('f-' + name); }
  function show(text, good) {
    msg.textContent = text;
    msg.hidden = !text;
    msg.classList.toggle('ok', !!good);
  }

  function fill(c) {
    FIELDS.forEach(function (k) { el(k).value = c ? (c[k] || '') : ''; });
    if (mode === 'edit') {
      el('code').disabled = true;               // the code never changes
      el('is_active').checked = c ? !!c.is_active : true;
    }
  }

  function collect() {
    var o = {};
    FIELDS.forEach(function (k) { o[k] = el(k).value; });
    if (mode === 'edit') { o.is_active = el('is_active').checked; }
    return o;
  }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    show('');
    saving.disabled = true;
    var req = mode === 'add'
      ? window.api.post('/api/companies', collect())
      : window.api.put('/api/companies/' + editingId, collect());
    req.then(function (r) {
      if (r.ok) {
        if (mode === 'add') {
          show('Saved company ' + r.company.code + ' - ' + r.company.name + '.', true);
          fill(null);
          el('code').focus();
        } else {
          closeEditor();
          loadList();
        }
      } else {
        show(r.error || 'Could not save.');
      }
    }).catch(function () { show('Cannot reach the server.'); })
      .then(function () { saving.disabled = false; });
  });

  document.getElementById('co-clear').addEventListener('click', function () {
    show('');
    if (mode === 'add') { fill(null); el('code').focus(); } else { closeEditor(); }
  });

  if (mode === 'add') { fill(null); el('code').focus(); return; }

  // ---------------- edit mode: pick from a list, then edit ----------------
  var pick = document.getElementById('co-pick');
  var editor = document.getElementById('co-editor');
  var body = document.querySelector('#co-table tbody');
  var search = document.getElementById('co-search');
  var timer = null;

  function closeEditor() {
    editor.hidden = true;
    pick.hidden = false;
    editingId = null;
    show('');
  }

  function cell(tr, text) {
    var td = document.createElement('td');
    td.textContent = text;
    tr.appendChild(td);
  }

  function loadList() {
    window.api.get('/api/companies?q=' + encodeURIComponent(search.value.trim())).then(function (r) {
      body.textContent = '';
      if (!r.ok) { return; }
      if (!r.companies.length) {
        var tr0 = document.createElement('tr');
        var td0 = document.createElement('td');
        td0.colSpan = 5;
        td0.className = 'empty';
        td0.textContent = 'No companies found.';
        tr0.appendChild(td0);
        body.appendChild(tr0);
      }
      r.companies.forEach(function (c) {
        var tr = document.createElement('tr');
        tr.className = 'clickable' + (c.is_active ? '' : ' inactive');
        cell(tr, c.code); cell(tr, c.name); cell(tr, c.city); cell(tr, c.gstin);
        cell(tr, c.is_active ? 'Active' : 'Inactive');
        tr.addEventListener('click', function () {
          editingId = c.id;
          fill(c);
          pick.hidden = true;
          editor.hidden = false;
          el('name').focus();
        });
        body.appendChild(tr);
      });
    });
  }

  search.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(loadList, 250);
  });
  loadList();
})();
