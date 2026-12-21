"""Group Ac master and its fixed starting groups."""
import os
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app                      # noqa: E402
from app.accounts import AccountGroup, seed_groups   # noqa: E402
from app.extensions import db                   # noqa: E402
from app.models import User                     # noqa: E402

H = {'X-PharmAI': '1'}
PW = secrets.token_urlsafe(12)


class GroupTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.app = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + self.path,
                               'TESTING': True, 'MIN_PASSWORD_LENGTH': 8})
        with self.app.app_context():
            db.create_all()
            seed_groups()
            u = User(user_code='01', user_name='T', level='1')
            u.set_password(PW)
            db.session.add(u)
            db.session.commit()
        self.c = self.app.test_client()
        self.assertEqual(self.c.post('/api/auth/login', json={'user_code': '01', 'password': PW},
                                     headers=H).status_code, 200)

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.unlink(self.path)

    def groups(self):
        return self.c.get('/api/groups').get_json()['groups']

    def test_seed_makes_five_and_is_repeatable(self):
        names = [g['name'] for g in self.groups()]
        self.assertEqual(sorted(names), ['Assets', 'Capital', 'Expenses', 'Income', 'Liabilities'])
        with self.app.app_context():
            self.assertEqual(seed_groups(), 0)
        self.assertEqual(len(self.groups()), 5)

    def test_add_sub_group_inherits_nature_and_shows_path(self):
        assets = [g for g in self.groups() if g['code'] == 'ASSET'][0]
        r = self.c.post('/api/groups', headers=H,
                        json={'parent_id': assets['id'], 'code': 'cur', 'name': 'Current Assets'})
        self.assertEqual(r.status_code, 201)
        g = r.get_json()['group']
        self.assertEqual((g['code'], g['nature_name'], g['path'], g['kind']),
                         ('CUR', 'Asset', 'Assets > Current Assets', 'Own'))
        r2 = self.c.post('/api/groups', headers=H,
                         json={'parent_id': g['id'], 'code': 'BANK', 'name': 'Bank Accounts'})
        self.assertEqual(r2.get_json()['group']['path'], 'Assets > Current Assets > Bank Accounts')

    def test_validation(self):
        assets = [g for g in self.groups() if g['code'] == 'ASSET'][0]
        post = lambda **kw: self.c.post('/api/groups', headers=H, json=kw).status_code
        self.assertEqual(post(code='X', name='x'), 400)                         # parent needed
        self.assertEqual(post(parent_id=assets['id'], code='ASSET', name='x'), 409)
        self.assertEqual(post(parent_id=9999, code='Q', name='x'), 400)
        self.assertEqual(post(parent_id=assets['id'], code='bad code', name='x'), 400)

    def test_starting_groups_are_locked_own_groups_editable(self):
        assets = [g for g in self.groups() if g['code'] == 'ASSET'][0]
        self.assertEqual(self.c.put('/api/groups/%d' % assets['id'], headers=H,
                                    json={'name': 'Hacked'}).status_code, 403)
        own = self.c.post('/api/groups', headers=H, json={
            'parent_id': assets['id'], 'code': 'CUR', 'name': 'Current'}).get_json()['group']
        r = self.c.put('/api/groups/%d' % own['id'], headers=H,
                       json={'name': 'Current Assets', 'is_active': False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()['group']['name'], 'Current Assets')

    def test_page_and_menu(self):
        self.assertEqual(self.c.get('/master/group').status_code, 200)
        names = [i['name'] for g in self.c.get('/api/menu').get_json()['menu'] for i in g['items']]
        self.assertIn('Group Ac', names)


if __name__ == '__main__':
    unittest.main()
