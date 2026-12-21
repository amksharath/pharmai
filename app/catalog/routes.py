"""Principal / Division / Product masters: one generic API and page driven by a field spec.

/api/principals, /api/divisions, /api/products   (GET list ?q=, GET one, POST add, PUT edit)
/master/principal, /master/division, /master/product   (the pages)
No delete: untick Active to retire a record. Operators (level O) are read-only.
"""
import re
from decimal import Decimal, InvalidOperation

from flask import Blueprint, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from ..auth import api_login_required, user_from_request
from ..extensions import db
from ..models import company_name, utcnow
from ..accounts.models import NATURES, AccountGroup
from sqlalchemy.orm import selectinload

from .models import DOSAGE_TYPES, SCHEDULES, Division, Molecule, Principal, Product, ProductMolecule, Tax

api_bp = Blueprint('catalog_api', __name__, url_prefix='/api')
web_bp = Blueprint('catalog_web', __name__, url_prefix='/master')

_CODE = re.compile(r'^[A-Z0-9_-]+$')
_GSTIN = re.compile(r'^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$')


def T(name, label, max, **kw):
    return dict(name=name, label=label, type='text', max=max, **kw)


def N(name, label, **kw):
    return dict(name=name, label=label, type='number', **kw)


def I(name, label, **kw):
    """A whole number; blank takes the default (0 unless given)."""
    kw.setdefault('default', 0)
    return dict(name=name, label=label, type='int', **kw)


def C(name, label, options, **kw):
    """A pick from a short fixed list of (value, label)."""
    return dict(name=name, label=label, type='choice', options=options, **kw)


def B(name, label, **kw):
    """A yes/no tick box."""
    kw.setdefault('default', False)
    return dict(name=name, label=label, type='bool', **kw)


def R(name, label, url, list_key, **kw):
    """A pick from another master."""
    return dict(name=name, label=label, type='ref', ref=dict(url=url, list=list_key), **kw)


def _next_code(model, width, prefix='', **scope):
    """Next number as a zero-padded code after an optional prefix: ALK01, ALK02... (division) or
    000001, 000002... (product). Fixed width, so the highest code sorts last."""
    last = (model.query.filter_by(**scope).filter(model.code.like(prefix + '%'),
                                                     db.func.length(model.code) == len(prefix) + width)
            .order_by(model.code.desc()).first())
    n = int(last.code[len(prefix):]) + 1 if last else 1
    if n >= 10 ** width:
        raise OverflowError('The code range is full (%d digits).' % width)
    return prefix + str(n).zfill(width)


def _molecules_clean(body):
    """Molecules sent with a product: [{molecule_id, strength}]. (None, None) = key not sent."""
    if 'molecules' not in body:
        return None, None
    items = body.get('molecules') or []
    if not isinstance(items, list) or len(items) > 10:
        return None, 'A product can have at most 10 molecules.'
    out, seen = [], set()
    for it in items:
        try:
            mid = int(it.get('molecule_id'))
        except (AttributeError, TypeError, ValueError):
            return None, 'Choose the molecule.'
        mol = db.session.get(Molecule, mid)
        if mol is None:
            return None, 'That molecule does not exist.'
        if mid in seen:
            return None, '%s is added twice.' % mol.name
        seen.add(mid)
        strength = str(it.get('strength') or '').strip()
        if len(strength) > 30:
            return None, 'Strength is too long (max 30).'
        out.append((mid, strength or None))
    return out, None


def _molecules_apply(row, items):
    """Make the product hold exactly these molecules: keep and update the ones still wanted,
    drop the rest, add the new ones (never delete and re-insert the same pair)."""
    wanted = dict(items)
    have = {pm.molecule_id: pm for pm in row.molecules}
    for mid, pm in have.items():
        if mid not in wanted:
            row.molecules.remove(pm)
    for mid, strength in items:
        if mid in have:
            have[mid].strength = strength
        else:
            row.molecules.append(ProductMolecule(molecule_id=mid, strength=strength))


def _product_extra(row, d):
    d['molecules'] = [{'molecule_id': pm.molecule_id, 'name': pm.molecule.name,
                       'strength': pm.strength or ''} for pm in row.molecules]
    d['molecule_names'] = ' + '.join(x['name'] for x in d['molecules'])


def _group_nature(vals):
    """A new group takes its nature from the group above it."""
    vals['nature'] = db.session.get(AccountGroup, vals['parent_id']).nature
    return None


# key -> everything the API and page need. Add a master by adding an entry.
MASTERS = {
    'groups': dict(
        model=AccountGroup, one='group', title='Group Ac', menu='Group Ac',
        page='group', search=('code', 'name'), before_add=_group_nature, lock_system=True,
        columns=[('path', 'Group'), ('code', 'Code'), ('nature_name', 'Nature'), ('kind', 'Type')],
        fields=[
            R('parent_id', 'Under group *', '/api/groups?active=1', 'groups',
              required=True, once=True),
            T('code', 'Code *', 10, required=True, upper=True, once=True, pattern='code'),
            T('name', 'Group name *', 100, required=True, wide=True),
        ]),
    'principals': dict(
        model=Principal, one='principal', title='Company', menu='Company (Principal)',
        page='principal', search=('code', 'name'),
        columns=[('code', 'Code'), ('name', 'Company'), ('city', 'City'), ('gstin', 'GSTIN')],
        fields=[
            T('code', 'Code (3 characters) *', 3, required=True, upper=True, once=True,
              exact=3, pattern='code3'),
            T('name', 'Company name *', 100, required=True, wide=True),
            T('short_name', 'Short name', 30),
            T('city', 'City', 40), T('state', 'State', 40), T('phone', 'Phone', 40),
            T('gstin', 'GSTIN', 15, upper=True, pattern='gstin'),
        ]),
    'divisions': dict(
        model=Division, one='division', title='Division', menu='Division',
        page='division', search=('code', 'name'), scope=('principal_id',),
        auto_code=lambda vals: _next_code(
        Division, 2, db.session.get(Principal, vals['principal_id']).code,
        principal_id=vals['principal_id']),
        columns=[('principal_name', 'Company'), ('code', 'Code'), ('name', 'Division')],
        fields=[
            R('principal_id', 'Company *', '/api/principals?active=1', 'principals',
              required=True, once=True),
            T('code', 'Code (auto)', 10, auto=True),
            T('name', 'Division name *', 100, required=True, wide=True),
        ]),
    'molecules': dict(
        model=Molecule, one='molecule', title='Molecule', menu='Molecule',
        page='molecule', search=('code', 'name'), unique_name=True,
        auto_code=lambda vals: _next_code(Molecule, 5),
        columns=[('code', 'Code'), ('name', 'Molecule')],
        fields=[
            T('code', 'Code (auto)', 6, auto=True),
            T('name', 'Molecule name *', 100, required=True, wide=True),
        ]),
    'taxes': dict(
        model=Tax, one='tax', title='Tax', menu='Tax',
        page='tax', search=('code', 'name'),
        auto_code=lambda vals: _next_code(Tax, 2),
        columns=[('code', 'Code'), ('name', 'Tax'), ('gst_rate', 'GST %')],
        fields=[
            T('code', 'Code (auto)', 6, auto=True),
            T('name', 'Tax name *', 30, required=True),
            N('gst_rate', 'GST % *', required=True, max=100),
        ]),
    'products': dict(
        model=Product, one='product', title='Product', menu='Product',
        page='product', search=('code', 'name', 'generic_name'),
        auto_code=lambda vals: _next_code(Product, 6),
        extra_clean=_molecules_clean, extra_apply=_molecules_apply, extra_dict=_product_extra,
        columns=[('principal_name', 'Company'), ('division_name', 'Division'),
                 ('code', 'Code'), ('name', 'Product'), ('molecule_names', 'Molecules'),
                 ('dosage_type_label', 'Type'), ('schedule', 'Sch'),
                 ('sales_pack', 'Pack'), ('mrp', 'MRP'), ('tax_name', 'Tax')],
        fields=[
            R('principal_id', 'Company *', '/api/principals?active=1', 'principals',
              required=True, virtual=True, section='Product detail'),
            R('division_id', 'Division *', '/api/divisions?active=1', 'divisions',
              required=True, depends_on='principal_id'),
            T('code', 'Code (auto)', 15, auto=True),
            T('name', 'Product name *', 100, required=True, wide=True),
            dict(name='molecules', label='Molecules (composition)', type='molecules', wide=True),
            T('generic_name', 'Generic name', 200, wide=True),
            T('short_name', 'Short name', 10), T('form', 'Form', 15), T('strength', 'Strength', 15),
            C('dosage_type', 'Dosage type', DOSAGE_TYPES), C('schedule', 'Drug schedule', SCHEDULES),
            T('sales_pack', 'Sales pack', 20), I('sales_units', 'Sales units', default=1, min=1),
            T('purchase_pack', 'Purchase pack', 20),
            I('purchase_units', 'Purchase units', default=1, min=1),
            I('retail_units', 'Retail units', default=1, min=1),
            R('tax_id', 'Tax *', '/api/taxes?active=1', 'taxes', required=True),
            T('hsn', 'HSN', 10), T('rack_no', 'Rack no', 15),
            N('mrp', 'MRP', section='Rate detail'), N('ptr', 'PTR'), N('pts', 'PTS'),
            N('purchase_rate', 'Buy rate'), N('sales_rate', 'Sale rate'), N('cost_rate', 'Cost rate'),
            N('purchase_discount', 'Discount % on purchase', max=100),
            N('sales_discount', 'Discount % on sale', max=100),
            N('max_discount', 'Max discount %', max=100),
            B('mrp_incl_tax', 'MRP includes tax'),
            B('check_mrp', 'Block sale when MRP is below sale rate', default=True),
            I('min_sale', 'Min sale qty', default=1, min=1, section='Billing limits'),
            I('multiple_sale', 'Sell in multiples of', default=1, min=1),
            I('max_sale', 'Max sale qty per bill (0 = no limit)'),
            I('min_purchase', 'Min purchase qty (0 = none)'),
            I('multiple_purchase', 'Buy in multiples of (0 = any)'),
            B('allow_cash_discount', 'Allow cash discount', default=True),
            B('allow_expiry_return', 'Allow expiry return', default=True),
            B('net_rate_item', 'Net rate item'),
            N('min_stock', 'Minimum stock', section='Stock levels', places=3, max=999999999),
            N('max_stock', 'Maximum stock', places=3, max=999999999),
            N('reorder_stock', 'Reorder level', places=3, max=999999999),
            B('on_hold', 'On hold (no sale or purchase)'),
        ]),
}


def _err(msg, status=400):
    return jsonify({'ok': False, 'error': msg}), status


def _can_write():
    return g.user.level in ('1', '0')


def _to_dict(row, spec):
    d = {'id': row.id, 'is_active': bool(row.is_active)}
    for f in spec['fields']:
        if f.get('virtual') or f['type'] == 'molecules':
            continue
        v = getattr(row, f['name'])
        if f['type'] == 'bool':
            d[f['name']] = bool(v)
        elif f['type'] == 'choice':
            d[f['name']] = v or ''
            d[f['name'] + '_label'] = dict(f['options']).get(v, '').split(' (')[0].split(' - ')[0]
        elif v is None:
            d[f['name']] = ''
        else:
            d[f['name']] = v if f['type'] in ('ref', 'int') else str(v)
    if spec['model'] is AccountGroup:
        d['path'] = row.path()
        d['nature_name'] = NATURES.get(row.nature, '')
        d['kind'] = 'System' if row.is_system else 'Own'
        d['is_system'] = bool(row.is_system)
    if spec['model'] is Division:
        d['principal_name'] = row.principal.name
    if spec['model'] is Product:
        d['division_name'] = row.division.name
        d['principal_id'] = row.division.principal_id
        d['tax_name'] = row.tax.name
        d['principal_name'] = row.division.principal.name
    if spec.get('extra_dict'):
        spec['extra_dict'](row, d)
    return d


def _clean(spec, body, row):
    """(values, error). row is None when adding; 'once' fields are then required, else kept."""
    vals = {}
    for f in spec['fields']:
        k = f['name']
        if f.get('auto') or f.get('virtual') or f['type'] == 'molecules' \
                or (row is not None and f.get('once')):
            continue                                   # a code never changes after it is saved
        raw = body.get(k)
        label = f['label'].replace(' *', '')
        low = label.split(' (')[0].lower()
        if f['type'] == 'bool':
            if k in body:
                vals[k] = str(raw).strip().lower() in ('1', 'true', 'on', 'y', 'yes')
            elif row is None:
                vals[k] = bool(f.get('default', False))
            continue
        if f['type'] == 'choice':
            pick = str(raw if raw is not None else '').strip().upper()
            if pick == '':
                if f.get('required'):
                    return None, 'Choose the %s.' % low
                vals[k] = None
            elif pick not in dict(f['options']):
                return None, 'Choose a valid %s.' % low
            else:
                vals[k] = pick
            continue
        if f['type'] == 'ref':
            if not f.get('required') and str(raw or '').strip() == '':
                vals[k] = None
                continue
            try:
                vals[k] = int(raw)
            except (TypeError, ValueError):
                return None, 'Choose the %s.' % low
            parent = {'principal_id': Principal, 'division_id': Division,
                      'parent_id': AccountGroup, 'tax_id': Tax}[k]
            if db.session.get(parent, vals[k]) is None:
                return None, 'That %s does not exist.' % low
            continue
        text = str(raw if raw is not None else '').strip()
        if f['type'] == 'int':
            if text == '':
                vals[k] = f.get('default', 0)
                continue
            if not re.match(r'^\d{1,7}$', text):
                return None, '%s must be a whole number.' % label.split(' (')[0]
            vals[k] = int(text)
            if vals[k] < f.get('min', 0):
                return None, '%s must be at least %d.' % (label.split(' (')[0], f.get('min', 0))
            continue
        if f['type'] == 'number':
            if not text:
                if f.get('required'):
                    return None, 'Enter the %s.' % low
                vals[k] = None
                continue
            try:
                n = Decimal(text)
            except InvalidOperation:
                return None, '%s must be a number.' % label
            if not n.is_finite() or n < 0 or n > Decimal(str(f.get('max', 9999999999))):
                return None, '%s is out of range.' % label
            vals[k] = n.quantize(Decimal(1).scaleb(-f.get('places', 2)))
            continue
        if f.get('upper'):
            text = text.upper()
        if len(text) > f['max']:
            return None, '%s is too long (max %d).' % (label, f['max'])
        if f.get('exact') and text and len(text) != f['exact']:
            return None, '%s must be exactly %d characters.' % (label.split(' (')[0], f['exact'])
        if f.get('required') and not text:
            return None, 'Enter the %s.' % low
        if text and f.get('pattern') == 'code' and not _CODE.match(text):
            return None, 'Code may use letters, digits, - and _ only.'
        if text and f.get('pattern') == 'code3' and not re.match(r'^[A-Z0-9]{3}$', text):
            return None, 'Code must be 3 letters or digits.'
        if text and f.get('pattern') == 'gstin' and not _GSTIN.match(text):
            return None, 'GSTIN is not valid (15 characters).'
        vals[k] = text if f.get('required') else (text or None)
    return vals, None


def _register(key, spec):
    model = spec['model']

    def list_rows():
        q = model.query
        if model is Division:
            q = q.join(Principal)
        if model is Product:
            q = q.join(Division).join(Principal).options(selectinload(Product.molecules))
        term = (request.args.get('q') or '').strip().replace('%', '').replace('_', '')
        if term:
            like = '%' + term + '%'
            conds = [getattr(model, c).ilike(like) for c in spec['search']]
            if model is Product:
                conds.append(Product.id.in_(
                    db.session.query(ProductMolecule.product_id).join(Molecule)
                    .filter(Molecule.name.ilike(like))))
            q = q.filter(db.or_(*conds))
        if request.args.get('active') == '1':
            q = q.filter(model.is_active.is_(True))
        for fk in ('principal_id', 'division_id'):
            v = request.args.get(fk, type=int)
            if v is not None and hasattr(model, fk):
                q = q.filter(getattr(model, fk) == v)
        if model is Division:
            q = q.order_by(Principal.name, model.name)
        elif model is Product:
            q = q.order_by(Principal.name, Division.name, model.name)
        elif model is Tax:
            q = q.order_by(model.code)
        else:
            q = q.order_by(model.name)
        out = [_to_dict(r, spec) for r in q.limit(500).all()]
        if model is AccountGroup:
            out.sort(key=lambda d: d['path'])
        return jsonify({'ok': True, key: out})

    def get_row(rid):
        r = db.session.get(model, rid)
        if r is None:
            return _err('No such %s.' % spec['one'], 404)
        return jsonify({'ok': True, spec['one']: _to_dict(r, spec)})

    def add_row():
        if not _can_write():
            return _err('You may not add %s records.' % spec['one'], 403)
        vals, err = _clean(spec, request.get_json(silent=True) or {}, None)
        if err:
            return _err(err)
        if spec.get('before_add'):
            err = spec['before_add'](vals)
            if err:
                return _err(err)
        extra, err = (spec['extra_clean'](request.get_json(silent=True) or {})
                      if spec.get('extra_clean') else (None, None))
        if err:
            return _err(err)
        if spec.get('unique_name') and model.query.filter(
                db.func.lower(model.name) == vals['name'].lower()).first():
            return _err('%s %s already exists.' % (spec['title'], vals['name']), 409)
        scope = {s: vals[s] for s in spec.get('scope', ())}
        for attempt in range(4):
            if spec.get('auto_code'):
                try:
                    vals['code'] = spec['auto_code'](vals)
                except OverflowError as e:
                    return _err(str(e), 409)
            elif model.query.filter_by(code=vals['code'], **scope).first():
                return _err('%s code %s already exists.' % (spec['title'], vals['code']), 409)
            r = model(created_by=g.user.user_code, is_active=True, **vals)
            db.session.add(r)
            if extra is not None:
                spec['extra_apply'](r, extra)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()          # another user took this number; try the next one
                if not spec.get('auto_code'):
                    return _err('%s code %s already exists.' % (spec['title'], vals['code']), 409)
                continue
            return jsonify({'ok': True, spec['one']: _to_dict(r, spec)}), 201
        return _err('Could not get a free code, please try again.', 409)

    def edit_row(rid):
        if not _can_write():
            return _err('You may not edit %s records.' % spec['one'], 403)
        r = db.session.get(model, rid)
        if r is None:
            return _err('No such %s.' % spec['one'], 404)
        if spec.get('lock_system') and r.is_system:
            return _err('Starting groups are fixed and cannot be changed.', 403)
        body = request.get_json(silent=True) or {}
        vals, err = _clean(spec, body, r)
        if err:
            return _err(err)
        extra, err = spec['extra_clean'](body) if spec.get('extra_clean') else (None, None)
        if err:
            return _err(err)
        if spec.get('unique_name') and 'name' in vals and model.query.filter(
                db.func.lower(model.name) == vals['name'].lower(), model.id != r.id).first():
            return _err('%s %s already exists.' % (spec['title'], vals['name']), 409)
        for k, v in vals.items():
            setattr(r, k, v)
        if extra is not None:
            spec['extra_apply'](r, extra)
        if 'is_active' in body:
            r.is_active = bool(body['is_active'])
        r.updated_by, r.updated_at = g.user.user_code, utcnow()
        db.session.commit()
        return jsonify({'ok': True, spec['one']: _to_dict(r, spec)})

    def page():
        user = user_from_request()
        if user is None:
            return redirect(url_for('web.login_page'))
        public = {k: v for k, v in spec.items() if k in ('title', 'one', 'columns', 'fields')}
        public['key'] = key
        public['fields'] = [{k: v for k, v in f.items() if k != 'pattern'} for f in spec['fields']]
        return render_template('master.html', user=user.public(), company=company_name(),
                               can_write=user.level in ('1', '0'), spec=public)

    p = '/' + key
    api_bp.add_url_rule(p, 'list_' + key, api_login_required(list_rows), methods=['GET'])
    api_bp.add_url_rule(p + '/<int:rid>', 'get_' + key, api_login_required(get_row), methods=['GET'])
    api_bp.add_url_rule(p, 'add_' + key, api_login_required(add_row), methods=['POST'])
    api_bp.add_url_rule(p + '/<int:rid>', 'edit_' + key, api_login_required(edit_row), methods=['PUT'])
    web_bp.add_url_rule('/' + spec['page'], 'page_' + key, page)


for _key, _spec in MASTERS.items():
    _register(_key, _spec)
