"""Company table. ASCII only."""
from ..extensions import db
from ..models import utcnow


class Company(db.Model):
    __tablename__ = 'companies'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    short_name = db.Column(db.String(30), nullable=True)
    address1 = db.Column(db.String(80), nullable=True)
    address2 = db.Column(db.String(80), nullable=True)
    city = db.Column(db.String(40), nullable=True)
    state = db.Column(db.String(40), nullable=True)
    pincode = db.Column(db.String(10), nullable=True)
    phone = db.Column(db.String(40), nullable=True)
    email = db.Column(db.String(80), nullable=True)
    gstin = db.Column(db.String(15), nullable=True)
    pan = db.Column(db.String(10), nullable=True)
    dl_no = db.Column(db.String(60), nullable=True)      # drug licence number(s)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.String(20), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_by = db.Column(db.String(20), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=True)

    FIELDS = ('code', 'name', 'short_name', 'address1', 'address2', 'city', 'state',
              'pincode', 'phone', 'email', 'gstin', 'pan', 'dl_no')

    def to_dict(self):
        d = {k: getattr(self, k) or '' for k in self.FIELDS}
        d['id'] = self.id
        d['is_active'] = bool(self.is_active)
        return d
