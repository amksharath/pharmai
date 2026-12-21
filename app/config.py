"""Settings, read from the environment / .env beside the project. ASCII only."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / 'instance'
load_dotenv(BASE_DIR / '.env', override=False)


def _text(key, default=''):
    v = os.getenv(key)
    return v.strip() if v and v.strip() else default


def _flag(key, default=False):
    v = _text(key)
    return default if not v else v.lower() in ('1', 'true', 'yes', 'on')


def _secret_key():
    """PHARMAI_SECRET, else a key generated once and kept in instance\\secret.key."""
    given = _text('PHARMAI_SECRET')
    if given:
        return given
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    path = INSTANCE_DIR / 'secret.key'
    if path.exists():
        return path.read_text(encoding='ascii').strip()
    key = secrets.token_hex(32)
    path.write_text(key, encoding='ascii')
    return key


class Config:
    APP_NAME = _text('PHARMAI_APP_NAME', 'PharmAI')      # the software's name
    VERSION = '0.1.0'

    SECRET_KEY = _secret_key()
    SQLALCHEMY_DATABASE_URI = _text(
        'DATABASE_URL', 'sqlite:///' + (INSTANCE_DIR / 'pharmai.db').as_posix())
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True}

    TOKEN_HOURS = int(_text('PHARMAI_TOKEN_HOURS', '10'))
    COOKIE_NAME = 'pai_token'
    COOKIE_SECURE = _flag('PHARMAI_COOKIE_SECURE', False)

    # The master administrator created by `manage.py init-db` (all rights).
    ADMIN_CODE = _text('PHARMAI_ADMIN_CODE', '01')
    ADMIN_NAME = _text('PHARMAI_ADMIN_NAME', 'Master Administrator')
    ADMIN_PASSWORD = _text('PHARMAI_ADMIN_PASSWORD', '')   # blank = random, shown once

    MAX_FAILED_LOGINS = 5          # then the account is locked for LOCK_MINUTES
    LOCK_MINUTES = 15
    MIN_PASSWORD_LENGTH = int(_text("PHARMAI_MIN_PASSWORD", "8"))  # dev may lower it

    HOST = _text('PHARMAI_HOST', '0.0.0.0')
    PORT = int(_text('PHARMAI_PORT', '5101'))
