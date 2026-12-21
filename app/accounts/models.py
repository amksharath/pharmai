"""Chart of accounts: account groups. ASCII only.

The five starting groups are created by the system and cannot be edited. Users add their own
groups beneath them; a group takes its nature (asset, liability...) from the group above it.
"""
from ..extensions import db
from ..models import AuditMixin

NATURES = {'A': 'Asset', 'L': 'Liability', 'I': 'Income', 'E': 'Expense', 'C': 'Capital'}

# (code, name, nature)
STARTING_GROUPS = [
    ('ASSET', 'Assets', 'A'),
    ('LIAB', 'Liabilities', 'L'),
    ('INCOME', 'Income', 'I'),
    ('EXPENSE', 'Expenses', 'E'),
    ('CAPITAL', 'Capital', 'C'),
]


class AccountGroup(AuditMixin, db.Model):
    __tablename__ = 'account_groups'

    id = db.Column(db.Integer, primary_key=True)
    parent_id = db.Column(db.Integer, db.ForeignKey('account_groups.id'), nullable=True, index=True)
    code = db.Column(db.String(10), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    nature = db.Column(db.String(1), nullable=False)
    is_system = db.Column(db.Boolean, nullable=False, default=False)

    parent = db.relationship('AccountGroup', remote_side=[id])

    def path(self):
        names, g = [], self
        while g is not None:
            names.append(g.name)
            g = g.parent
        return ' > '.join(reversed(names))


def seed_groups():
    """Create the starting groups that are missing. Safe to repeat. Returns how many were made."""
    made = 0
    for code, name, nature in STARTING_GROUPS:
        if not AccountGroup.query.filter_by(code=code).first():
            db.session.add(AccountGroup(code=code, name=name, nature=nature, is_system=True,
                                        created_by='system'))
            made += 1
    if made:
        db.session.commit()
    return made
