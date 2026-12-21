"""Molecule master, molecules on a product, and the dosage type / drug schedule fields."""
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


class MoleculeTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.app = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + self.path,
                               'TESTING': True, 'MIN_PASSWORD_LENGTH': 8})
        with self.app.app_context():
            db.create_all()
            seed_taxes()
            u = User(user_code='01', user_name='T', level='1')
            u.set_password(PW)
            db.session.add(u)
            db.session.commit()
        self.c = self.app.test_client()
        self.assertEqual(self.c.post('/api/auth/login', json={'user_code': '01', 'password': PW},
                                     headers=H).status_code, 200)
        pid = self.c.post('/api/principals', json={'code': 'ALK', 'name': 'Alkem'},
                          headers=H).get_json()['principal']['id']
        self.did = self.c.post('/api/divisions', json={'principal_id': pid, 'name': 'D'},
                               headers=H).get_json()['division']['id']

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.unlink(self.path)

    def mol(self, name):
        r = self.c.post('/api/molecules', json={'name': name}, headers=H)
        self.assertEqual(r.status_code, 201, r.get_json())
        return r.get_json()['molecule']

    def product(self, **kw):
        body = {'division_id': self.did, 'tax_id': 2, 'name': 'Tab A'}
        body.update(kw)
        return self.c.post('/api/products', json=body, headers=H)

    def test_molecule_codes_and_duplicate_names(self):
        a, b = self.mol('Paracetamol'), self.mol('Caffeine')
        self.assertEqual((a['code'], b['code']), ('00001', '00002'))
        for dup in ('paracetamol', 'PARACETAMOL '):
            self.assertEqual(self.c.post('/api/molecules', json={'name': dup}, headers=H).status_code, 409)
        self.assertEqual(self.c.post('/api/molecules', json={'name': ''}, headers=H).status_code, 400)
        # renaming onto another molecule is refused, renaming itself is fine
        self.assertEqual(self.c.put('/api/molecules/%d' % b['id'], json={'name': 'paracetamol'}, headers=H).status_code, 409)
        self.assertEqual(self.c.put('/api/molecules/%d' % a['id'], json={'name': 'Paracetamol IP'}, headers=H).status_code, 200)
        found = self.c.get('/api/molecules?q=caff').get_json()['molecules']
        self.assertEqual([m['name'] for m in found], ['Caffeine'])

    def test_product_with_molecules_round_trip_and_replace(self):
        a, b = self.mol('Paracetamol'), self.mol('Caffeine')
        r = self.product(molecules=[{'molecule_id': a['id'], 'strength': '500 mg'},
                                    {'molecule_id': b['id'], 'strength': '30 mg'}])
        self.assertEqual(r.status_code, 201)
        p = r.get_json()['product']
        self.assertEqual(p['molecule_names'], 'Paracetamol + Caffeine')
        self.assertEqual([(m['name'], m['strength']) for m in p['molecules']],
                         [('Paracetamol', '500 mg'), ('Caffeine', '30 mg')])
        # a product found by its molecule name
        self.assertEqual(len(self.c.get('/api/products?q=caffeine').get_json()['products']), 1)
        base = {'division_id': self.did, 'tax_id': 2, 'name': 'Tab A'}
        # editing without the key keeps them; sending a new list replaces them
        e = self.c.put('/api/products/%d' % p['id'], json=base, headers=H).get_json()['product']
        self.assertEqual(len(e['molecules']), 2)
        e = self.c.put('/api/products/%d' % p['id'], headers=H,
                       json=dict(base, molecules=[{'molecule_id': b['id']}])).get_json()['product']
        self.assertEqual([m['name'] for m in e['molecules']], ['Caffeine'])
        e = self.c.put('/api/products/%d' % p['id'], json=dict(base, molecules=[]), headers=H).get_json()['product']
        self.assertEqual((e['molecules'], e['molecule_names']), ([], ''))

    def test_molecule_validation(self):
        a = self.mol('Paracetamol')
        ok = {'molecule_id': a['id']}
        self.assertEqual(self.product(molecules=[ok, ok]).status_code, 400)               # twice
        self.assertEqual(self.product(molecules=[{'molecule_id': 999}]).status_code, 400)
        self.assertEqual(self.product(molecules=[{'molecule_id': 'x'}]).status_code, 400)
        self.assertEqual(self.product(molecules=[dict(ok, strength='x' * 31)]).status_code, 400)
        self.assertEqual(self.product(molecules=[ok] * 11).status_code, 400)
        self.assertEqual(self.product(molecules='nope').status_code, 400)

    def test_dosage_type_and_schedule(self):
        p = self.product(dosage_type='so', schedule='h1').get_json()['product']
        self.assertEqual((p['dosage_type'], p['dosage_type_label'], p['schedule']), ('SO', 'Solid oral', 'H1'))
        blank = self.product().get_json()['product']
        self.assertEqual((blank['dosage_type'], blank['schedule']), ('', ''))
        self.assertEqual(self.product(schedule='ZZ').status_code, 400)
        self.assertEqual(self.product(dosage_type='QQ').status_code, 400)

    def test_page_and_menu(self):
        self.assertEqual(self.c.get('/master/molecule').status_code, 200)
        names = [i['name'] for g in self.c.get('/api/menu').get_json()['menu'] for i in g['items']]
        self.assertIn('Molecule', names)


if __name__ == '__main__':
    unittest.main()
