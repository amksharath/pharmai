"""Company (principal) > Division > Product masters."""
import os
import secrets
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app                      # noqa: E402
from app.catalog import seed_taxes              # noqa: E402
from app.extensions import db                   # noqa: E402
from app.models import User                     # noqa: E402

H = {'X-PharmAI': '1'}
PW = secrets.token_urlsafe(12)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.app = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + self.path,
                               'TESTING': True, 'MIN_PASSWORD_LENGTH': 8})
        with self.app.app_context():
            db.create_all()
            seed_taxes()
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

    def chain(self, c):
        p = c.post('/api/principals', json={'code': 'alk', 'name': 'Alkem Laboratories'}, headers=H)
        self.assertEqual(p.status_code, 201)
        pid = p.get_json()['principal']['id']
        d = c.post('/api/divisions', json={'principal_id': pid, 'name': 'Div One'}, headers=H)
        self.assertEqual(d.status_code, 201)
        did = d.get_json()['division']['id']
        return pid, did

    def test_chain_and_auto_codes(self):
        c = self.client()
        pid, did = self.chain(c)
        d2 = c.post('/api/divisions', json={'principal_id': pid, 'name': 'Div Two', 'code': 'HACK'}, headers=H)
        self.assertEqual(d2.get_json()['division']['code'], 'ALK02')      # typed code ignored
        codes = [d['code'] for d in c.get('/api/divisions').get_json()['divisions']]
        self.assertEqual(sorted(codes), ['ALK01', 'ALK02'])
        # numbering restarts per company
        p2 = c.post('/api/principals', json={'code': 'cip', 'name': 'Cipla'}, headers=H).get_json()['principal']['id']
        d3 = c.post('/api/divisions', json={'principal_id': p2, 'name': 'X'}, headers=H)
        self.assertEqual(d3.get_json()['division']['code'], 'CIP01')
        # products: one stand-alone series
        r = c.post('/api/products', headers=H, json={
            'division_id': did, 'tax_id': 3, 'name': 'Tab A', 'sales_pack': '10x10', 'mrp': '123.456'})
        self.assertEqual(r.status_code, 201)
        prod = r.get_json()['product']
        self.assertEqual((prod['code'], prod['mrp'], prod['tax_name']), ('000001', '123.46', '12%'))
        self.assertEqual((prod['division_name'], prod['principal_name']), ('Div One', 'Alkem Laboratories'))
        other = c.post('/api/products', headers=H, json={'division_id': d3.get_json()['division']['id'], 'tax_id': 1, 'name': 'Tab B'})
        self.assertEqual(other.get_json()['product']['code'], '000002')
        self.assertEqual(len(c.get('/api/products?q=tab+a').get_json()['products']), 1)

    def test_validation_and_duplicates(self):
        c = self.client()
        pid, did = self.chain(c)
        post = lambda url, **kw: c.post(url, json=kw, headers=H).status_code
        self.assertEqual(post('/api/principals', code='ALK', name='x'), 409)
        self.assertEqual(post('/api/principals', code='AB', name='x'), 400)       # not 3 characters
        self.assertEqual(post('/api/principals', code='ABCD', name='x'), 400)
        self.assertEqual(post('/api/principals', code='A-B', name='x'), 400)
        self.assertEqual(post('/api/principals', code='Z12', name='x', gstin='bad'), 400)
        self.assertEqual(post('/api/divisions', principal_id=999, name='x'), 400)
        self.assertEqual(post('/api/divisions', principal_id=pid), 400)                      # name needed
        self.assertEqual(post('/api/products', division_id=did, tax_id=1, name='x', mrp='-1'), 400)
        self.assertEqual(post('/api/products', division_id=did, tax_id=1, name='x', mrp='abc'), 400)

    def test_edit_keeps_code_and_can_retire(self):
        c = self.client()
        pid, did = self.chain(c)
        r = c.put('/api/principals/%d' % pid, headers=H,
                  json={'code': 'HAK', 'name': 'Alkem Ltd', 'is_active': False})
        self.assertEqual(r.status_code, 200)
        p = r.get_json()['principal']
        self.assertEqual((p['code'], p['name'], p['is_active']), ('ALK', 'Alkem Ltd', False))
        self.assertEqual(c.get('/api/principals?active=1').get_json()['principals'], [])
        d = c.put('/api/divisions/%d' % did, headers=H, json={'code': 'ZZZ99', 'name': 'Renamed'}).get_json()['division']
        self.assertEqual((d['code'], d['name']), ('ALK01', 'Renamed'))

    def test_operator_is_read_only_and_login_required(self):
        c = self.client('05')
        self.assertEqual(c.post('/api/principals', json={'code': 'X', 'name': 'x'}, headers=H).status_code, 403)
        self.assertEqual(c.get('/api/principals').status_code, 200)
        anon = self.app.test_client()
        self.assertEqual(anon.get('/api/products').status_code, 401)
        self.assertEqual(anon.get('/master/product').status_code, 302)

    def test_pages_and_menu(self):
        c = self.client()
        for page in ('principal', 'division', 'product'):
            r = c.get('/master/' + page)
            self.assertEqual(r.status_code, 200, page)
        self.assertEqual(c.get('/static/js/master.js').status_code, 200)
        menu = c.get('/api/menu').get_json()['menu']
        names = [i['name'] for g in menu for i in g['items']]
        for n in ('Company (Principal)', 'Division', 'Product'):
            self.assertIn(n, names)


if __name__ == '__main__':
    unittest.main()
