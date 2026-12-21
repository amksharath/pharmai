"""PharmAI command line.

  python manage.py init-db          create the tables and master admin 01 (safe to repeat)
  python manage.py create-admin     add the first administrator (asks for the password)
  python manage.py create-user      add another user (asks for the password)
  python manage.py unlock CODE      clear a lockout and the failed-attempt count
  python manage.py serve            run with Waitress (any OS)
  python manage.py dev              run the Flask dev server with reload
"""
import argparse
import getpass
import os
import secrets
import sys

from app import create_app
from app.extensions import db
from app.models import LEVELS, User


def _ask_password(min_len):
    while True:
        a = getpass.getpass('Password: ')
        if len(a) < min_len:
            print('At least %d characters.' % min_len)
            continue
        if a != getpass.getpass('Password again: '):
            print('The two entries differ.')
            continue
        return a


def _create(app, code, name, level, password):
    with app.app_context():
        if User.query.filter_by(user_code=code).first():
            print('User %s already exists.' % code)
            return 1
        u = User(user_code=code, user_name=name, level=level)
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
        print('Created %s (%s) as %s.' % (code, name, LEVELS[level]))
        return 0


def ensure_master_admin(app):
    """Make sure user 01 exists as administrator (all rights). Returns the password if it was
    just created (from PHARMAI_ADMIN_PASSWORD, else random), else None. Never resets an
    existing user's password."""
    with app.app_context():
        code, cfg = app.config['ADMIN_CODE'], app.config
        u = User.query.filter_by(user_code=code).first()
        if u:
            if u.level != '1' or not u.is_active:
                u.level, u.is_active = '1', True
                db.session.commit()
            return None
        pw = cfg['ADMIN_PASSWORD'] or secrets.token_urlsafe(9)
        if len(pw) < app.config['MIN_PASSWORD_LENGTH']:
            raise SystemExit('PHARMAI_ADMIN_PASSWORD must be at least %d characters.'
                             % app.config['MIN_PASSWORD_LENGTH'])
        u = User(user_code=code, user_name=cfg['ADMIN_NAME'], level='1')
        u.set_password(pw)
        db.session.add(u)
        db.session.commit()
        return pw


def main(argv=None):
    p = argparse.ArgumentParser(description='PharmAI')
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('init-db')
    for name in ('create-admin', 'create-user'):
        c = sub.add_parser(name)
        c.add_argument('--code', help='user code, for example 01')
        c.add_argument('--name', help='full name')
        if name == 'create-user':
            c.add_argument('--level', choices=sorted(LEVELS), default='0',
                           help='1 administrator, 0 user, O operator')
    u = sub.add_parser('unlock')
    u.add_argument('code')
    sub.add_parser('serve')
    sub.add_parser('dev')
    args = p.parse_args(argv)

    app = create_app()
    cfg = app.config

    if args.cmd == 'init-db':
        with app.app_context():
            db.create_all()
        print('Tables ready: %s' % cfg['SQLALCHEMY_DATABASE_URI'].split('@')[-1])
        from app.accounts import seed_groups
        from app.catalog import seed_taxes
        with app.app_context():
            n = seed_groups()
            t = seed_taxes()
        if t:
            print('Created %d starting tax slabs.' % t)
        if n:
            print('Created %d starting account groups.' % n)
        pw = ensure_master_admin(app)
        if pw:
            print('Created user %s (%s), all rights.' % (cfg['ADMIN_CODE'], cfg['ADMIN_NAME']))
            if not cfg['ADMIN_PASSWORD']:
                print('Password (shown once, change it after login): %s' % pw)
        return 0

    if args.cmd in ('create-admin', 'create-user'):
        code = (args.code or input('User code: ')).strip()
        name = (args.name or input('Full name: ')).strip()
        if not code or not name:
            print('Code and name are required.')
            return 1
        level = '1' if args.cmd == 'create-admin' else args.level
        return _create(app, code, name, level, _ask_password(cfg['MIN_PASSWORD_LENGTH']))

    if args.cmd == 'unlock':
        with app.app_context():
            u = User.query.filter_by(user_code=args.code).first()
            if not u:
                print('No such user.')
                return 1
            u.failed_attempts, u.locked_until = 0, None
            db.session.commit()
        print('Unlocked %s.' % args.code)
        return 0

    if args.cmd == 'serve':
        from waitress import serve
        print('PharmAI on http://%s:%s' % (cfg['HOST'], cfg['PORT']))
        serve(app, host=cfg['HOST'], port=cfg['PORT'], threads=4)
        return 0

    if args.cmd == 'dev':
        app.run(host=cfg['HOST'], port=cfg['PORT'], debug=True)
        return 0


if __name__ == '__main__':
    sys.exit(main())
