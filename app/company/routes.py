"""Company API (/api/companies) and its two pages. There is deliberately no delete."""
import re

from flask import (Blueprint, current_app, g, jsonify, redirect, render_template, request,
                   url_for)

from ..auth import api_login_required, user_from_request
from ..extensions import db
from ..models import company_name, utcnow
from .models import Company

api_bp = Blueprint('companies_api', __name__, url_prefix='/api/companies')
web_bp = Blueprint('companies_web', __name__, url_prefix='/master/company')

_MAX = {'code': 10, 'name': 100, 'short_name': 30, 'address1': 80, 'address2': 80, 'city': 40,
        'state': 40, 'pincode': 10, 'phone': 40, 'email': 80, 'gstin': 15, 'pan': 10, 'dl_no': 60}
_GSTIN = re.compile(r'^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$')
_PAN = re.compile(r'^[A-Z]{5}\d{4}[A-Z]$')
_CODE = re.compile(r'^[A-Z0-9_-]+$')
_EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _err(msg, status=400):
    return jsonify({'ok': False, 'error': msg}), status


def _clean(body, creating):
    """Return (values, error)."""
    vals = {}
    for k in Company.FIELDS:
        vals[k] = str(body.get(k) or '').strip()
        if len(vals[k]) > _MAX[k]:
            return None, '%s is too long (max %d).' % (k, _MAX[k])
    for k in ('code', 'gstin', 'pan'):
        vals[k] = vals[k].upper()
    if creating:
        if not vals['code']:
            return None, 'Enter the company code.'
        if not _CODE.match(vals['code']):
            return None, 'Code may use letters, digits, - and _ only.'
    if not vals['name']:
        return None, 'Enter the company name.'
    if vals['gstin'] and not _GSTIN.match(vals['gstin']):
        return None, 'GSTIN is not valid (15 characters).'
    if vals['pan'] and not _PAN.match(vals['pan']):
        return None, 'PAN is not valid (10 characters).'
    if vals['email'] and not _EMAIL.match(vals['email']):
        return None, 'Email is not valid.'
    return vals, None


def _can_write():
    return g.user.level in ('1', '0')      # operators are read-only


@api_bp.route('', methods=['GET'])
@api_login_required
def list_companies():
    q = Company.query
    term = (request.args.get('q') or '').strip()
    if term:
        like = '%' + term.replace('%', '').replace('_', '') + '%'
        q = q.filter(db.or_(Company.name.ilike(like), Company.code.ilike(like)))
    rows = q.order_by(Company.name).limit(500).all()
    return jsonify({'ok': True, 'companies': [c.to_dict() for c in rows]})


@api_bp.route('/<int:cid>', methods=['GET'])
@api_login_required
def get_company(cid):
    c = db.session.get(Company, cid)
    if c is None:
        return _err('No such company.', 404)
    return jsonify({'ok': True, 'company': c.to_dict()})


@api_bp.route('', methods=['POST'])
@api_login_required
def add_company():
    if not _can_write():
        return _err('You may not add companies.', 403)
    vals, err = _clean(request.get_json(silent=True) or {}, True)
    if err:
        return _err(err)
    if Company.query.filter_by(code=vals['code']).first():
        return _err('Company code %s already exists.' % vals['code'], 409)
    c = Company(created_by=g.user.user_code, is_active=True, **vals)
    db.session.add(c)
    db.session.commit()
    return jsonify({'ok': True, 'company': c.to_dict()}), 201


@api_bp.route('/<int:cid>', methods=['PUT'])
@api_login_required
def edit_company(cid):
    if not _can_write():
        return _err('You may not edit companies.', 403)
    c = db.session.get(Company, cid)
    if c is None:
        return _err('No such company.', 404)
    body = request.get_json(silent=True) or {}
    vals, err = _clean(body, False)
    if err:
        return _err(err)
    vals.pop('code')                       # the code never changes
    for k, v in vals.items():
        setattr(c, k, v)
    if 'is_active' in body:
        c.is_active = bool(body['is_active'])
    c.updated_by, c.updated_at = g.user.user_code, utcnow()
    db.session.commit()
    return jsonify({'ok': True, 'company': c.to_dict()})


def _page(template):
    user = user_from_request()
    if user is None:
        return redirect(url_for('web.login_page'))
    return render_template(template, user=user.public(), company=company_name(),
                           can_write=user.level in ('1', '0'))


@web_bp.route('/add')
def add_page():
    return _page('company_add.html')


@web_bp.route('/edit')
def edit_page():
    return _page('company_edit.html')
