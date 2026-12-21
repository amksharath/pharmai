"""Login API: /api/auth/login, /logout, /me, /change-password. ASCII only.

The browser keeps a signed token in an HttpOnly, SameSite=Strict cookie; other API clients may
send it as 'Authorization: Bearer <token>'. A cookie-authenticated change (POST etc.) must also
carry the header 'X-PharmAI: 1', which a page on another site cannot add.
"""
from datetime import timedelta
from functools import wraps

import jwt
from flask import Blueprint, current_app, g, jsonify, request

from .extensions import db
from .models import LoginLog, User, company_name, utcnow

bp = Blueprint('auth', __name__, url_prefix='/api/auth')

_SAFE = ('GET', 'HEAD', 'OPTIONS')
# A hash to compare against when the user code is unknown, so the reply takes as long either way.
_DUMMY = None


def _dummy_hash():
    global _DUMMY
    if _DUMMY is None:
        from werkzeug.security import generate_password_hash
        _DUMMY = generate_password_hash('not-a-real-password')
    return _DUMMY


def _err(msg, status):
    return jsonify({'ok': False, 'error': msg}), status


# ---------------------------------------------------------------- tokens

def issue_token(user):
    now = utcnow()
    payload = {'sub': user.user_code, 'ver': user.token_version,
               'iat': now, 'exp': now + timedelta(hours=current_app.config['TOKEN_HOURS'])}
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')


def _token_from_request():
    """(token, from_cookie)."""
    h = request.headers.get('Authorization', '')
    if h.lower().startswith('bearer '):
        return h[7:].strip(), False
    return request.cookies.get(current_app.config['COOKIE_NAME']), True


def user_from_request():
    """The logged-in User, or None. Does not check the CSRF header (see api_login_required)."""
    token, _ = _token_from_request()
    if not token:
        return None
    try:
        data = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
    except jwt.PyJWTError:
        return None
    user = User.query.filter_by(user_code=data.get('sub')).first()
    if user is None or not user.is_active or user.token_version != data.get('ver'):
        return None
    return user


def api_login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = user_from_request()
        if user is None:
            return _err('Please log in.', 401)
        _, from_cookie = _token_from_request()
        if from_cookie and request.method not in _SAFE and request.headers.get('X-PharmAI') != '1':
            return _err('Missing request header.', 400)
        g.user = user
        return f(*args, **kwargs)
    return wrapper


def api_admin_required(f):
    @wraps(f)
    @api_login_required
    def wrapper(*args, **kwargs):
        if not g.user.is_admin:
            return _err('Administrator only.', 403)
        return f(*args, **kwargs)
    return wrapper


def _set_cookie(resp, token):
    cfg = current_app.config
    resp.set_cookie(cfg['COOKIE_NAME'], token, max_age=cfg['TOKEN_HOURS'] * 3600,
                    httponly=True, samesite='Strict', secure=cfg['COOKIE_SECURE'], path='/')


def _log(user_code, success, reason):
    db.session.add(LoginLog(user_code=(user_code or '')[:40], success=success,
                            reason=reason, ip=(request.remote_addr or '')[:64]))
    db.session.commit()


# ---------------------------------------------------------------- routes

@bp.route('/login', methods=['POST'])
def login():
    if request.headers.get('X-PharmAI') != '1':
        return _err('Missing request header.', 400)
    body = request.get_json(silent=True) or {}
    code = str(body.get('user_code') or '').strip()
    password = str(body.get('password') or '')
    if not code or not password:
        return _err('Enter the user code and password.', 400)

    cfg = current_app.config
    user = User.query.filter_by(user_code=code).first()
    if user is None:
        from werkzeug.security import check_password_hash
        check_password_hash(_dummy_hash(), password)
        _log(code, False, 'unknown user')
        return _err('Wrong user code or password.', 401)

    if not user.is_active:
        _log(code, False, 'disabled')
        return _err('This account is disabled. Ask the administrator.', 403)

    now = utcnow()
    if user.locked_until and user.locked_until > now:
        mins = int((user.locked_until - now).total_seconds() // 60) + 1
        _log(code, False, 'locked')
        return _err('Too many wrong passwords. Try again in %d minute(s).' % mins, 423)

    if not user.check_password(password):
        user.failed_attempts = (user.failed_attempts or 0) + 1
        reason = 'wrong password'
        if user.failed_attempts >= cfg['MAX_FAILED_LOGINS']:
            user.locked_until = now + timedelta(minutes=cfg['LOCK_MINUTES'])
            user.failed_attempts = 0
            reason = 'wrong password, locked'
        db.session.commit()
        _log(code, False, reason)
        return _err('Wrong user code or password.', 401)

    user.failed_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    db.session.commit()
    _log(code, True, 'ok')
    resp = jsonify({'ok': True, 'user': user.public()})
    _set_cookie(resp, issue_token(user))
    return resp


@bp.route('/logout', methods=['POST'])
def logout():
    resp = jsonify({'ok': True})
    resp.delete_cookie(current_app.config['COOKIE_NAME'], path='/')
    return resp


@bp.route('/me')
@api_login_required
def me():
    return jsonify({'ok': True, 'user': g.user.public(),
                    'company': company_name()})


@bp.route('/change-password', methods=['POST'])
@api_login_required
def change_password():
    user = g.user
    if not user.allow_change_password:
        return _err('Your account may not change its password.', 403)
    body = request.get_json(silent=True) or {}
    old, new = str(body.get('old_password') or ''), str(body.get('new_password') or '')
    if not user.check_password(old):
        return _err('The current password is wrong.', 400)
    n = current_app.config['MIN_PASSWORD_LENGTH']
    if len(new) < n:
        return _err('The new password needs at least %d characters.' % n, 400)
    if new == old:
        return _err('The new password must differ from the current one.', 400)
    user.set_password(new)
    user.token_version += 1                       # every other session is logged out
    db.session.commit()
    resp = jsonify({'ok': True})
    _set_cookie(resp, issue_token(user))          # keep this one
    return resp
