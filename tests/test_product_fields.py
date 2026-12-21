"""Tax master and the full Product form (rates, billing limits, stock levels)."""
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


class ProductFieldTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        self.app = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + self.path,
                               'TESTING': True, 'MIN_PASSWORD_LENGTH': 8})
        with self.app.app_context():
            db.create_all()
            self.assertEqual(seed_taxes(), 4)
            self.assertEqual(seed_taxes(), 0)             # repeatable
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

    def product(self, **kw):
        body = {'division_id': self.did, 'tax_id': 2, 'name': 'Tab A'}
        body.update(kw)
        return self.c.post('/api/products', json=body, headers=H)

    def test_tax_master_seed_and_auto_codes(self):
        taxes = self.c.get('/api/taxes').get_json()['taxes']
        self.assertEqual([(t['code'], t['name'], t['gst_rate']) for t in taxes],
                         [('01', 'Exempt', '0.00'), ('02', '5%', '5.00'),
                          ('03', '12%', '12.00'), ('04', '18%', '18.00')])
        r = self.c.post('/api/taxes', json={'name': '28%', 'gst_rate': '28'}, headers=H)
        self.assertEqual((r.status_code, r.get_json()['tax']['code']), (201, '05'))
        self.assertEqual(self.c.post('/api/taxes', json={'name': 'x'}, headers=H).status_code, 400)
        self.assertEqual(self.c.post('/api/taxes', json={'name': 'x', 'gst_rate': '101'},
                                     headers=H).status_code, 400)

    def test_defaults_when_only_required_fields_given(self):
        p = self.product().get_json()['product']
        self.assertEqual((p['sales_units'], p['purchase_units'], p['retail_units']), (1, 1, 1))
        self.assertEqual((p['min_sale'], p['multiple_sale'], p['max_sale']), (1, 1, 0))
        self.assertTrue(p['check_mrp'] and p['allow_cash_discount'] and p['allow_expiry_return'])
        self.assertFalse(p['mrp_incl_tax'] or p['net_rate_item'] or p['on_hold'])
        self.assertEqual((p['mrp'], p['tax_name']), ('', '5%'))

    def test_full_record_round_trip(self):
        r = self.product(generic_name='Paracetamol', form='Tab', strength='500mg',
                         sales_pack='10x10', sales_units=100, rack_no='A1', hsn='3004',
                         mrp='100', ptr='80.5', pts='75', purchase_rate='70', sales_rate='78',
                         max_discount='10', mrp_incl_tax=True, check_mrp=False,
                         min_sale=2, multiple_sale=2, max_sale=50, min_stock='10.5',
                         reorder_stock='20', allow_expiry_return=False, on_hold=True)
        self.assertEqual(r.status_code, 201)
        p = r.get_json()['product']
        self.assertEqual((p['ptr'], p['max_discount'], p['min_stock']), ('80.50', '10.00', '10.500'))
        self.assertEqual((p['sales_units'], p['max_sale']), (100, 50))
        self.assertTrue(p['mrp_incl_tax'] and p['on_hold'])
        self.assertFalse(p['check_mrp'] or p['allow_expiry_return'])
        # edit: flags sent as false really switch off; code and a missing flag are kept
        e = self.c.put('/api/products/%d' % p['id'], headers=H,
                       json={"division_id": self.did, "tax_id": 3, "name": "Tab A2", "generic_name": "Paracetamol",
                             'on_hold': False}).get_json()['product']
        self.assertEqual((e['name'], e['tax_name'], e['on_hold']), ('Tab A2', '12%', False))
        self.assertEqual(e['code'], p['code'])
        self.assertEqual(len(self.c.get('/api/products?q=paracet').get_json()['products']), 1)

    def test_validation(self):
        self.assertEqual(self.product(tax_id='').status_code, 400)
        self.assertEqual(self.product(tax_id=99).status_code, 400)
        self.assertEqual(self.product(sales_units=0).status_code, 400)       # at least 1
        self.assertEqual(self.product(min_sale='-1').status_code, 400)
        self.assertEqual(self.product(min_sale=0).status_code, 400)          # at least 1
        self.assertEqual(self.product(multiple_sale=0).status_code, 400)
        self.assertEqual(self.product(max_sale='1.5').status_code, 400)
        self.assertEqual(self.product(max_discount='150').status_code, 400)
        self.assertEqual(self.product(min_stock='abc').status_code, 400)
        self.assertEqual(self.product(sales_units='').get_json()['product']['sales_units'], 1)

    def test_pages_and_menu(self):
        self.assertEqual(self.c.get('/master/tax').status_code, 200)
        names = [i['name'] for g in self.c.get('/api/menu').get_json()['menu'] for i in g['items']]
        self.assertIn('Tax', names)


if __name__ == '__main__':
    unittest.main()
