"""Tables for the basic system: users and the login log. ASCII only.

User levels:
  '1' administrator, '0' normal user, 'O' operator (read-mostly).
Rights per program are added with the first module that needs them.
"""
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

LEVELS = {'1': 'Administrator', '0': 'User', 'O': 'Operator'}


def utcnow():
    """Naive UTC time (what the database stores)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    user_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    user_name = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    level = db.Column(db.String(1), nullable=False, default='0')
    allow_change_password = db.Column(db.Boolean, nullable=False, default=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    failed_attempts = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)
    token_version = db.Column(db.Integer, nullable=False, default=1)  # bump = every token dies
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def set_password(self, plain):
        self.password_hash = generate_password_hash(plain)

    def check_password(self, plain):
        return check_password_hash(self.password_hash, plain)

    @property
    def is_admin(self):
        return self.level == '1'

    @property
    def role(self):
        return LEVELS.get(self.level, 'User')

    def has_right(self, program_code, action='view'):
        """Administrators (level 1) have every right on every program. Per-program rights for
        other levels arrive with the rights module."""
        if not self.is_active:
            return False
        return self.is_admin

    def public(self):
        return {'code': self.user_code, 'name': self.user_name,
                'level': self.level, 'role': self.role,
                'can_change_password': bool(self.allow_change_password),
                'all_rights': self.is_admin}


class LoginLog(db.Model):
    __tablename__ = 'login_log'

    id = db.Column(db.Integer, primary_key=True)
    at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    user_code = db.Column(db.String(40), nullable=True, index=True)
    success = db.Column(db.Boolean, nullable=False)
    reason = db.Column(db.String(60), nullable=True)
    ip = db.Column(db.String(64), nullable=True)


def company_name():
    """Name of the company this install belongs to: the first active company record,
    or '' until one is added (Master > Add Company)."""
    from .company.models import Company     # imported here: the company package imports this one
    c = Company.query.filter_by(is_active=True).order_by(Company.id).first()
    return c.name if c else ''


class AuditMixin(object):
    """Active flag and who/when columns shared by the master tables."""
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.String(20), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_by = db.Column(db.String(20), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=True)
