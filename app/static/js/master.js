/* Generic master screen: a searchable list, and one form for New / Edit.
   Everything (fields, columns, API path) comes from the spec the server puts on the page. */
(function () {
  'use strict';

  var root = document.getElementById('ms-root');
  var spec = JSON.parse(root.getAttribute('data-spec'));
  var canWrite = root.getAttribute('data-write') === '1';
  var base = '/api/' + spec.key;
  var pick = document.getElementById('ms-pick');
  var editor = document.getElementById('ms-editor');
  var form = document.getElementById('ms-form');
  var head = document.querySelector('#ms-table thead');
  var body = document.querySelector('#ms-table tbody');
  var search = document.getElementById('ms-search');
  var editingId = null;
  var msg, saveBtn, timer = null;
  var mols = [], autoGeneric = '', renderMols = function () {};

  function field(name) { return document.getElementById('f-' + name); }
  function show(text, good) {
    msg.textContent = text;
    msg.hidden = !text;
    msg.classList.toggle('ok', !!good);
  }
  function td(tr, text) {
    var c = document.createElement('td');
    c.textContent = text;
    tr.appendChild(c);
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) { e.className = cls; }
    if (text) { e.textContent = text; }
    return e;
  }

  // ---------- molecules picker (product screen) ----------
  function updateGeneric() {
    var g = field('generic_name');
    var names = mols.map(function (m) { return m.name; }).join(' + ').slice(0, 200);
    if (g && (g.value === '' || g.value === autoGeneric)) { g.value = names; }
    autoGeneric = names;
  }

  function buildMolecules(f) {
    var box = el('div', 'field wide molecules');
    box.appendChild(el('label', '', f.label));
    var row = el('div', 'mol-row');
    var name = document.createElement('input');
    name.type = 'text'; name.id = 'mol-name'; name.maxLength = 100; name.autocomplete = 'off';
    name.placeholder = 'Type a molecule name';
    name.setAttribute('list', 'mol-list');
    var dl = document.createElement('datalist');
    dl.id = 'mol-list';
    var str = document.createElement('input');
    str.type = 'text'; str.id = 'mol-strength'; str.maxLength = 30; str.placeholder = 'Strength, e.g. 500 mg';
    var add = el('button', 'btn btn-plain btn-inline', 'Add');
    add.type = 'button'; add.id = 'mol-add';
    row.appendChild(name); row.appendChild(str); row.appendChild(add); row.appendChild(dl);
    var chips = el('div', 'mol-chips');
    box.appendChild(row);
    box.appendChild(chips);
    box.appendChild(el('div', 'hint', 'If the molecule is not in the list, type it and press "Create & add".'));
    var timerM = null;

    function lookup(q) {
      return window.api.get('/api/molecules?active=1&q=' + encodeURIComponent(q)).then(function (r) {
        return r.molecules || [];
      });
    }
    function exact(list, q) {
      return list.filter(function (o) { return o.name.toLowerCase() === q.toLowerCase(); })[0] || null;
    }

    renderMols = function (silent) {
      chips.textContent = '';
      mols.forEach(function (m, i) {
        var chip = el('span', 'chip', m.name + (m.strength ? ' ' + m.strength : ''));
        var x = el('button', '', '\u00d7');
        x.type = 'button'; x.title = 'Remove';
        x.addEventListener('click', function () { mols.splice(i, 1); renderMols(); });
        chip.appendChild(x);
        chips.appendChild(chip);
      });
      if (!silent) { updateGeneric(); }
    };

    name.addEventListener('input', function () {
      clearTimeout(timerM);
      timerM = setTimeout(function () {
        var q = name.value.trim();
        lookup(q).then(function (list) {
          if (q !== name.value.trim()) { return; }
          dl.textContent = '';
          list.slice(0, 30).forEach(function (o) {
            var op = document.createElement('option');
            op.value = o.name;
            dl.appendChild(op);
          });
          add.textContent = (!q || exact(list, q)) ? 'Add' : 'Create & add';
        });
      }, 200);
    });

    function take(m) {
      if (mols.some(function (x) { return x.molecule_id === m.id; })) {
        show('That molecule is already added.');
        return;
      }
      show('');
      mols.push({ molecule_id: m.id, name: m.name, strength: str.value.trim() });
      name.value = ''; str.value = ''; add.textContent = 'Add';
      renderMols();
      name.focus();
    }

    function addNow() {
      var q = name.value.trim();
      if (!q) { return; }
      lookup(q).then(function (list) {
        var hit = exact(list, q);
        if (hit) { take(hit); return; }
        window.api.post('/api/molecules', { name: q }).then(function (r) {
          if (r.ok) { take(r.molecule); } else { show(r.error || 'Could not create the molecule.'); }
        });
      });
    }
    add.addEventListener('click', addNow);
    [name, str].forEach(function (inp) {
      inp.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter') { ev.preventDefault(); addNow(); }
      });
    });
    return box;
  }

  // ---------- build the form once ----------
  function buildForm() {
    spec.fields.forEach(function (f) {
      if (f.section) { form.appendChild(el('h3', 'section', f.section)); }
      if (f.type === 'molecules') { form.appendChild(buildMolecules(f)); return; }
      var box = el('div', 'field' + (f.wide ? ' wide' : ''));
      var lab = el('label', f.type === 'bool' ? 'check' : '', f.type === 'bool' ? '' : f.label);
      lab.setAttribute('for', 'f-' + f.name);
      var inp;
      if (f.type === 'ref' || f.type === 'choice') {
        inp = document.createElement('select');
        if (f.type === 'choice') {
          inp.appendChild(new Option('- not set -', ''));
          f.options.forEach(function (o) { inp.appendChild(new Option(o[1], o[0])); });
        }
      } else {
        inp = document.createElement('input');
        inp.type = f.type === 'bool' ? 'checkbox' : 'text';
        if (f.type === 'number') { inp.inputMode = 'decimal'; }
        if (f.type === 'int') { inp.inputMode = 'numeric'; }
        if (f.max && f.type === 'text') { inp.maxLength = f.max; }
      }
      inp.id = 'f-' + f.name;
      inp.name = f.name;
      if (f.type === 'bool') {
        lab.appendChild(inp);
        lab.appendChild(document.createTextNode(' ' + f.label));
        box.appendChild(lab);
      } else {
        box.appendChild(lab);
        box.appendChild(inp);
      }
      form.appendChild(box);
    });
    var act = el('div', 'field');
    var lab2 = el('label', 'check');
    var cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.id = 'f-is_active';
    lab2.appendChild(cb);
    lab2.appendChild(document.createTextNode(' Active'));
    act.appendChild(lab2);
    form.appendChild(act);
    msg = el('div', 'msg wide');
    msg.setAttribute('role', 'alert');
    msg.hidden = true;
    form.appendChild(msg);
    var bar = el('div', 'form-actions wide');
    saveBtn = el('button', 'btn btn-primary', 'Save');
    saveBtn.type = 'submit';
    saveBtn.disabled = !canWrite;
    var cancel = el('button', 'btn btn-plain', 'Cancel');
    cancel.type = 'button';
    cancel.addEventListener('click', closeEditor);
    bar.appendChild(saveBtn);
    bar.appendChild(cancel);
    form.appendChild(bar);
  }

  // A dropdown that depends on another (Division on Company) is filled when that one is chosen.
  function loadDependent(f, parentValue, selected) {
    var sel = field(f.name);
    sel.textContent = '';
    if (!parentValue) {
      var pf = spec.fields.filter(function (x) { return x.name === f.depends_on; })[0];
      sel.appendChild(new Option('- choose ' + pf.label.replace(' *', '').toLowerCase() + ' first -', ''));
      sel.disabled = true;
      return Promise.resolve();
    }
    sel.disabled = false;
    sel.appendChild(new Option('- choose -', ''));
    var sep = f.ref.url.indexOf('?') < 0 ? '?' : '&';
    return window.api.get(f.ref.url + sep + f.depends_on + '=' + encodeURIComponent(parentValue)).then(function (r) {
      (r[f.ref.list] || []).forEach(function (o) {
        sel.appendChild(new Option(o.code + ' - ' + o.name, o.id));
      });
      if (selected) { sel.value = selected; }
    });
  }

  function wireDependents() {
    spec.fields.filter(function (f) { return f.depends_on; }).forEach(function (f) {
      field(f.depends_on).addEventListener('change', function () {
        loadDependent(f, field(f.depends_on).value, '');
      });
    });
  }

  // Fill the dropdowns from the master they point at.
  function loadRefs() {
    return Promise.all(spec.fields.filter(function (f) { return f.type === 'ref' && !f.depends_on; }).map(function (f) {
      return window.api.get(f.ref.url).then(function (r) {
        var sel = field(f.name);
        var cur = sel.value;
        sel.textContent = '';
        sel.appendChild(new Option('- choose -', ''));
        (r[f.ref.list] || []).forEach(function (o) {
          var label = o.path ? o.path : (o.principal_name ? o.principal_name + ' > ' + o.name : o.code + ' - ' + o.name);
          sel.appendChild(new Option(label, o.id));
        });
        if (cur) { sel.value = cur; }
      });
    }));
  }

  function openEditor(rec, keep) {
    editingId = rec ? rec.id : null;
    spec.fields.forEach(function (f) {
      if (f.type === 'molecules') { return; }
      var inp = field(f.name);
      var v = rec ? rec[f.name] : f.default;
      if (f.type === 'bool') { inp.checked = !!v; } else { inp.value = (v === undefined || v === null) ? '' : v; }
      inp.disabled = !!(rec && f.once) || !!f.auto;   // codes never change; auto codes are not typed
      if (f.auto) { inp.placeholder = 'Assigned when saved'; }
    });
    field('is_active').checked = rec ? !!rec.is_active : true;
    field('is_active').disabled = !rec;
    mols = rec ? (rec.molecules || []).map(function (m) { return { molecule_id: m.molecule_id, name: m.name, strength: m.strength }; }) : [];
    var joined = mols.map(function (m) { return m.name; }).join(' + ').slice(0, 200);
    var gen = spec.fields.some(function (f) { return f.name === 'generic_name'; }) ? field('generic_name').value : '';
    autoGeneric = (rec && gen !== joined) ? '\u0000' : joined;
    renderMols(true);
    spec.fields.filter(function (f) { return f.depends_on; }).forEach(function (f) {
      var parent = rec ? rec[f.depends_on] : (keep ? keep[f.depends_on] : '');
      field(f.depends_on).value = parent || '';
      loadDependent(f, parent, rec ? rec[f.name] : (keep ? keep[f.name] : ''));
    });
    show('');
    pick.hidden = true;
    editor.hidden = false;
    var first = spec.fields.filter(function (f) { return !f.auto && !(rec && f.once); })[0];
    field(first.name).focus();
  }

  function closeEditor() {
    editor.hidden = true;
    pick.hidden = false;
    editingId = null;
    show('');
  }

  function collect() {
    var o = {};
    spec.fields.forEach(function (f) {
      if (f.type === 'molecules') { o.molecules = mols; return; }
      o[f.name] = f.type === 'bool' ? field(f.name).checked : field(f.name).value;
    });
    if (editingId) { o.is_active = field('is_active').checked; }
    return o;
  }

  function onSubmit(ev) {
    ev.preventDefault();
    show('');
    saveBtn.disabled = true;
    var adding = !editingId;
    var req = adding ? window.api.post(base, collect()) : window.api.put(base + '/' + editingId, collect());
    req.then(function (r) {
      if (r.ok) {
        loadRefs();                              // a new company/division shows in the next dropdown
        if (adding) {
          var kept = {};
          spec.fields.forEach(function (f) {
            if (f.depends_on) { kept[f.depends_on] = field(f.depends_on).value; kept[f.name] = field(f.name).value; }
          });
          openEditor(null, kept);
          show('Saved ' + r[spec.one].code + ' - ' + r[spec.one].name + '.', true);
        } else {
          closeEditor();
        }
        loadList();
      } else {
        show(r.error || 'Could not save.');
      }
    }).catch(function () { show('Cannot reach the server.'); })
      .then(function () { saveBtn.disabled = !canWrite; });
  }

  // ---------- list ----------
  function buildHead() {
    var tr = document.createElement('tr');
    spec.columns.forEach(function (c) { tr.appendChild(el('th', '', c[1])); });
    tr.appendChild(el('th', '', 'Status'));
    head.appendChild(tr);
  }

  function loadList() {
    window.api.get(base + '?q=' + encodeURIComponent(search.value.trim())).then(function (r) {
      body.textContent = '';
      if (!r.ok) { return; }
      var rows = r[spec.key] || [];
      if (!rows.length) {
        var tr0 = document.createElement('tr');
        var c0 = el('td', 'empty', 'Nothing found.');
        c0.colSpan = spec.columns.length + 1;
        tr0.appendChild(c0);
        body.appendChild(tr0);
      }
      rows.forEach(function (rec) {
        var tr = document.createElement('tr');
        tr.className = 'clickable' + (rec.is_active ? '' : ' inactive');
        spec.columns.forEach(function (c) { td(tr, rec[c[0]] || ''); });
        td(tr, rec.is_active ? 'Active' : 'Inactive');
        tr.addEventListener('click', function () { openEditor(rec); });
        body.appendChild(tr);
      });
    });
  }

  buildForm();
  buildHead();
  form.addEventListener('submit', onSubmit);
  wireDependents();
  var newBtn = document.getElementById('ms-new');
  if (newBtn) { newBtn.addEventListener('click', function () { openEditor(null); }); }
  search.addEventListener('input', function () {
    clearTimeout(timer);
    timer = setTimeout(loadList, 250);
  });
  loadRefs().then(loadList);
})();
