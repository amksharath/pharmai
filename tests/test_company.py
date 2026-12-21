"""Company add/edit tests. Run: venv\\Scripts\\python.exe -m unittest discover -s tests -v"""
import os
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app                      # noqa: E402
from app.extensions import db                   # noqa: E402
from app.models import User                     # noqa: E402

H = {'X-PharmAI': '1'}
PW = secrets.token_urlsafe(12)


class CompanyTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.app = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + self.path.replace('\\', '/'),
                               'TESTING': True})
        with self.app.app_context():
            db.create_all()
            for code, level in (('01', '1'), ('05', 'O')):
                u = User(user_code=code, user_name='T' + code, level=level)
                u.set_password(PW)
                db.session.add(u)
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.unlink(self.path)

    def client(self, code='01'):
        c = self.app.test_client()
        r = c.post('/api/auth/login', json={'user_code': code, 'password': PW}, headers=H)
        self.assertEqual(r.status_code, 200)
        return c

    def test_needs_login(self):
        c = self.app.test_client()
        self.assertEqual(c.get('/api/companies').status_code, 401)
        self.assertEqual(c.get('/master/company/add').status_code, 302)

    def test_menu_has_two_options(self):
        r = self.client().get('/api/menu').get_json()
        names = [i['name'] for g in r['menu'] if g['key'] == 'master' for i in g['items']]
        self.assertIn('Add Company', names)
        self.assertIn('Edit Company', names)

    def test_pages_render(self):
        c = self.client()
        self.assertEqual(c.get('/master/company/add').status_code, 200)
        self.assertEqual(c.get('/master/company/edit').status_code, 200)

    def test_add_and_edit(self):
        c = self.client()
        r = c.post('/api/companies', json={'code': 'abc', 'name': 'ABC Pharma',
                                           'gstin': '33aaaaa0000a1z5'}, headers=H)
        self.assertEqual(r.status_code, 201)
        co = r.get_json()['company']
        self.assertEqual(co['code'], 'ABC')
        self.assertEqual(co['gstin'], '33AAAAA0000A1Z5')
        r = c.put('/api/companies/%d' % co['id'],
                  json={'code': 'ZZZ', 'name': 'ABC Pharma Ltd', 'city': 'Chennai',
                        'is_active': False}, headers=H)
        self.assertEqual(r.status_code, 200)
        got = c.get('/api/companies/%d' % co['id']).get_json()['company']
        self.assertEqual(got['name'], 'ABC Pharma Ltd')
        self.assertEqual(got['code'], 'ABC')            # code is fixed
        self.assertFalse(got['is_active'])
        self.assertEqual(len(c.get('/api/companies?q=chen').get_json()['companies']), 0)
        self.assertEqual(len(c.get('/api/companies?q=abc').get_json()['companies']), 1)

    def test_validation_and_duplicate(self):
        c = self.client()
        self.assertEqual(c.post('/api/companies', json={'name': 'x'}, headers=H).status_code, 400)
        self.assertEqual(c.post('/api/companies', json={'code': 'A', 'name': ''}, headers=H).status_code, 400)
        self.assertEqual(c.post('/api/companies', json={'code': 'A', 'name': 'x', 'gstin': 'bad'},
                                headers=H).status_code, 400)
        self.assertEqual(c.post('/api/companies', json={'code': 'A', 'name': 'x'}, headers=H).status_code, 201)
        self.assertEqual(c.post('/api/companies', json={'code': 'a', 'name': 'y'}, headers=H).status_code, 409)

    def test_no_delete(self):
        c = self.client()
        cid = c.post('/api/companies', json={'code': 'A', 'name': 'x'}, headers=H).get_json()['company']['id']
        self.assertEqual(c.delete('/api/companies/%d' % cid, headers=H).status_code, 405)
        self.assertEqual(c.delete('/api/companies', headers=H).status_code, 405)

    def test_operator_read_only(self):
        a = self.client()
        cid = a.post('/api/companies', json={'code': 'A', 'name': 'x'}, headers=H).get_json()['company']['id']
        o = self.client('05')
        self.assertEqual(o.get('/api/companies').status_code, 200)
        self.assertEqual(o.post('/api/companies', json={'code': 'B', 'name': 'y'}, headers=H).status_code, 403)
        self.assertEqual(o.put('/api/companies/%d' % cid, json={'name': 'z'}, headers=H).status_code, 403)

    def test_csrf_header_needed(self):
        c = self.client()
        self.assertEqual(c.post('/api/companies', json={'code': 'A', 'name': 'x'}).status_code, 400)


if __name__ == '__main__':
    unittest.main()
