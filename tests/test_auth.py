"""Login flow tests. Run: venv\\Scripts\\python.exe -m unittest discover -s tests -v

Uses a throwaway SQLite database; the password is generated for the run and never printed.
"""
import os
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app                      # noqa: E402
from app.extensions import db                   # noqa: E402
from app.models import LoginLog, User           # noqa: E402

H = {'X-PharmAI': '1'}
PW = secrets.token_urlsafe(12)


class AuthTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.app = create_app({"MIN_PASSWORD_LENGTH": 8, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + self.path.replace('\\', '/'),
                               'TESTING': True})
        with self.app.app_context():
            db.create_all()
            u = User(user_code='01', user_name='Test Admin', level='1')
            u.set_password(PW)
            op = User(user_code='05', user_name='Test Operator', level='O', allow_change_password=False)
            op.set_password(PW)
            db.session.add_all([u, op])
            db.session.commit()
        self.c = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        try:
            os.remove(self.path)
        except OSError:
            pass

    def login(self, code='01', pw=None, client=None):
        return (client or self.c).post('/api/auth/login', json={'user_code': code,
                                       'password': PW if pw is None else pw}, headers=H)

    # ---- basics
    def test_health_is_open(self):
        r = self.c.get('/api/health')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()['ok'])

    def test_pages_redirect_when_logged_out(self):
        self.assertEqual(self.c.get('/dashboard').status_code, 302)
        self.assertIn('/login', self.c.get('/dashboard').headers['Location'])
        self.assertIn('/login', self.c.get('/').headers['Location'])
        self.assertEqual(self.c.get('/login').status_code, 200)

    def test_api_needs_login(self):
        self.assertEqual(self.c.get('/api/menu').status_code, 401)
        self.assertEqual(self.c.get('/api/auth/me').status_code, 401)

    # ---- login
    def test_good_login_sets_cookie_and_opens_dashboard(self):
        r = self.login()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['user']['code'], '01')
        cookie = r.headers.get('Set-Cookie', '')
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=Strict', cookie)
        self.assertEqual(self.c.get('/dashboard').status_code, 200)
        self.assertEqual(self.c.get('/login').status_code, 302)
        me = self.c.get('/api/auth/me').get_json()
        self.assertEqual(me['user']['role'], 'Administrator')
        menu = self.c.get('/api/menu').get_json()['menu']
        self.assertEqual([g['title'] for g in menu],
                         ['Master', 'Transaction', 'Query', 'Report', 'Utility', 'Others'])
        self.assertTrue(all(g['items'] == [] for g in menu if g['key'] != 'master'))  # only Master has programs

    def test_wrong_password_and_unknown_user_same_message(self):
        a = self.login(pw='wrong-password-1')
        b = self.login(code='99', pw='wrong-password-1')
        self.assertEqual((a.status_code, b.status_code), (401, 401))
        self.assertEqual(a.get_json()['error'], b.get_json()['error'])

    def test_login_needs_header(self):
        r = self.c.post('/api/auth/login', json={'user_code': '01', 'password': PW})
        self.assertEqual(r.status_code, 400)

    def test_lockout_after_five_wrong(self):
        for _ in range(5):
            self.assertEqual(self.login(pw='nope-nope-1').status_code, 401)
        r = self.login()                                   # correct password, but locked
        self.assertEqual(r.status_code, 423)
        with self.app.app_context():
            u = User.query.filter_by(user_code='01').first()
            u.locked_until = None
            db.session.commit()
        self.assertEqual(self.login().status_code, 200)

    def test_disabled_user_refused(self):
        with self.app.app_context():
            User.query.filter_by(user_code='01').first().is_active = False
            db.session.commit()
        self.assertEqual(self.login().status_code, 403)

    def test_login_log_written(self):
        self.login(pw='nope-nope-1')
        self.login()
        with self.app.app_context():
            rows = LoginLog.query.order_by(LoginLog.id).all()
            self.assertEqual([r.success for r in rows], [False, True])
            self.assertFalse(any(PW in (r.reason or '') for r in rows))

    def test_password_is_hashed(self):
        with self.app.app_context():
            u = User.query.filter_by(user_code='01').first()
            self.assertNotIn(PW, u.password_hash)
            self.assertTrue(u.check_password(PW))

    # ---- logout, csrf, tokens
    def test_logout_clears_session(self):
        self.login()
        self.assertEqual(self.c.post('/api/auth/logout', headers=H).status_code, 200)
        self.assertEqual(self.c.get('/api/auth/me').status_code, 401)

    def test_cookie_post_needs_header(self):
        self.login()
        r = self.c.post('/api/auth/change-password', json={'old_password': PW, 'new_password': 'x' * 12})
        self.assertEqual(r.status_code, 400)

    def test_bearer_token_works_without_header(self):
        self.login()
        token = self.c.get_cookie('pai_token').value
        other = self.app.test_client()
        r = other.get('/api/auth/me', headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(r.status_code, 200)
        bad = other.get('/api/auth/me', headers={'Authorization': 'Bearer abc.def.ghi'})
        self.assertEqual(bad.status_code, 401)

    # ---- change password
    def test_change_password_flow(self):
        self.login()
        other = self.app.test_client()
        self.login(client=other)                           # a second session
        new = secrets.token_urlsafe(12)
        self.assertEqual(self.c.post('/api/auth/change-password', headers=H,
                         json={'old_password': 'wrong-old-1', 'new_password': new}).status_code, 400)
        self.assertEqual(self.c.post('/api/auth/change-password', headers=H,
                         json={'old_password': PW, 'new_password': 'short'}).status_code, 400)
        r = self.c.post('/api/auth/change-password', headers=H,
                        json={'old_password': PW, 'new_password': new})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get('/api/auth/me').status_code, 200)      # this session survives
        self.assertEqual(other.get('/api/auth/me').status_code, 401)       # the other one is out
        self.assertEqual(self.login(pw=PW, client=self.app.test_client()).status_code, 401)
        self.assertEqual(self.login(pw=new, client=self.app.test_client()).status_code, 200)

    def test_operator_cannot_change_password(self):
        self.login(code='05')
        r = self.c.post('/api/auth/change-password', headers=H,
                        json={'old_password': PW, 'new_password': secrets.token_urlsafe(12)})
        self.assertEqual(r.status_code, 403)

    # ---- headers
    def test_security_headers(self):
        r = self.c.get('/login')
        self.assertIn("default-src 'self'", r.headers['Content-Security-Policy'])
        self.assertEqual(r.headers['X-Frame-Options'], 'DENY')

    def test_static_assets_served(self):
        for p in ('css/app.css', 'js/api.js', 'js/login.js', 'js/dashboard.js'):
            self.assertEqual(self.c.get('/static/' + p).status_code, 200, p)


if __name__ == '__main__':
    unittest.main()
