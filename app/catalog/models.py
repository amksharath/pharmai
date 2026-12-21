"""Product catalog: Tax, and Principal company > Division > Product. ASCII only.

A principal is a supplier such as ALKEM; it owns divisions; each product sits in one division.
(Own-business company details live in app.company, a different thing.) Money is Numeric.
"""
from decimal import Decimal

from ..extensions import db
from ..models import AuditMixin


class Tax(AuditMixin, db.Model):
    """A GST slab a product can be given: 'Exempt' 0, '5%' 5, '12%' 12, '18%' 18..."""
    __tablename__ = 'taxes'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(6), unique=True, nullable=False, index=True)
    name = db.Column(db.String(30), nullable=False)
    gst_rate = db.Column(db.Numeric(5, 2), nullable=False)


# How the medicine is taken (by route / form)
DOSAGE_TYPES = [
    ('SO', 'Solid oral (tablets, capsules, powders)'),
    ('LO', 'Liquid oral (syrups, suspensions, drops)'),
    ('PA', 'Parenteral (injectables)'),
    ('TT', 'Topical and transdermal (creams, gels, patches)'),
    ('IO', 'Inhalation, ophthalmic and ENT'),
]
# How it may be sold under the Drugs and Cosmetics Rules
SCHEDULES = [
    ('OTC', 'OTC - no prescription needed'),
    ('H', 'Schedule H - prescription only'),
    ('H1', 'Schedule H1 - prescription, register kept'),
    ('X', 'Schedule X - restricted, special licence'),
]

STARTING_TAXES = [('Exempt', '0'), ('5%', '5'), ('12%', '12'), ('18%', '18')]


def seed_taxes():
    """Create the usual slabs when there are none yet. Returns how many were made."""
    if Tax.query.first() is not None:
        return 0
    for i, (name, rate) in enumerate(STARTING_TAXES, 1):
        db.session.add(Tax(code=str(i).zfill(2), name=name, gst_rate=Decimal(rate),
                           created_by='system'))
    db.session.commit()
    return len(STARTING_TAXES)


class Principal(AuditMixin, db.Model):
    __tablename__ = 'principals'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    short_name = db.Column(db.String(30), nullable=True)
    city = db.Column(db.String(40), nullable=True)
    state = db.Column(db.String(40), nullable=True)
    phone = db.Column(db.String(40), nullable=True)
    gstin = db.Column(db.String(15), nullable=True)

    divisions = db.relationship('Division', back_populates='principal')


class Division(AuditMixin, db.Model):
    __tablename__ = 'divisions'
    __table_args__ = (db.UniqueConstraint('principal_id', 'code', name='uq_division_code'),)

    id = db.Column(db.Integer, primary_key=True)
    principal_id = db.Column(db.Integer, db.ForeignKey('principals.id'), nullable=False, index=True)
    code = db.Column(db.String(10), nullable=False)
    name = db.Column(db.String(100), nullable=False, index=True)

    principal = db.relationship('Principal', back_populates='divisions')
    products = db.relationship('Product', back_populates='division')


def _money(): return db.Column(db.Numeric(12, 2), nullable=True)
def _pct(): return db.Column(db.Numeric(5, 2), nullable=True)
def _qty(): return db.Column(db.Numeric(12, 3), nullable=True)
def _count(default): return db.Column(db.Integer, nullable=False, default=default)
def _flag(default): return db.Column(db.Boolean, nullable=False, default=default)


class Product(AuditMixin, db.Model):
    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True)
    division_id = db.Column(db.Integer, db.ForeignKey('divisions.id'), nullable=False, index=True)
    tax_id = db.Column(db.Integer, db.ForeignKey('taxes.id'), nullable=False, index=True)
    code = db.Column(db.String(15), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    generic_name = db.Column(db.String(200), nullable=True)
    short_name = db.Column(db.String(10), nullable=True)
    form = db.Column(db.String(15), nullable=True)
    dosage_type = db.Column(db.String(2), nullable=True)     # see DOSAGE_TYPES
    schedule = db.Column(db.String(3), nullable=True)        # see SCHEDULES
    strength = db.Column(db.String(15), nullable=True)
    sales_pack = db.Column(db.String(20), nullable=True)
    purchase_pack = db.Column(db.String(20), nullable=True)
    sales_units = _count(1)          # loose units in one sales pack
    purchase_units = _count(1)
    retail_units = _count(1)
    hsn = db.Column(db.String(10), nullable=True)
    rack_no = db.Column(db.String(15), nullable=True)
    # rates
    mrp = _money()
    ptr = _money()
    pts = _money()
    purchase_rate = _money()
    sales_rate = _money()
    cost_rate = _money()
    purchase_discount = _pct()
    sales_discount = _pct()
    max_discount = _pct()
    mrp_incl_tax = _flag(False)
    check_mrp = _flag(True)          # block a sale when MRP is below the sale rate
    # billing limits (0 = no limit)
    min_sale = _count(1)
    multiple_sale = _count(1)
    max_sale = _count(0)
    min_purchase = _count(0)
    multiple_purchase = _count(0)
    allow_cash_discount = _flag(True)
    allow_expiry_return = _flag(True)
    net_rate_item = _flag(False)
    # stock levels
    min_stock = _qty()
    max_stock = _qty()
    reorder_stock = _qty()
    on_hold = _flag(False)

    division = db.relationship('Division', back_populates='products')
    tax = db.relationship('Tax')
    molecules = db.relationship('ProductMolecule', cascade='all, delete-orphan',
                                order_by='ProductMolecule.id')


class Molecule(AuditMixin, db.Model):
    """A generic / salt name such as Paracetamol. Products point at one or more of these."""
    __tablename__ = 'molecules'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(6), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)


class ProductMolecule(db.Model):
    """One molecule inside a product, with its strength ('500 mg'). A combination has several."""
    __tablename__ = 'product_molecules'
    __table_args__ = (db.UniqueConstraint('product_id', 'molecule_id', name='uq_product_molecule'),)

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    molecule_id = db.Column(db.Integer, db.ForeignKey('molecules.id'), nullable=False, index=True)
    strength = db.Column(db.String(30), nullable=True)

    molecule = db.relationship('Molecule')
