"""PharmAI application factory."""
from flask import Flask, request

from .config import Config
from .extensions import db


def create_app(config_overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)

    from . import models  # noqa: F401  (registers the tables)
    from .api import bp as api_bp
    from .auth import bp as auth_bp
    from .web import bp as web_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(web_bp)
    from .company import api_bp as company_api, web_bp as company_web
    app.register_blueprint(company_api)
    app.register_blueprint(company_web)
    from . import accounts  # noqa: F401  (registers the Group Ac program)
    from .catalog import api_bp as catalog_api, web_bp as catalog_web
    app.register_blueprint(catalog_api)
    app.register_blueprint(catalog_web)

    @app.after_request
    def headers(resp):
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        resp.headers['X-Frame-Options'] = 'DENY'
        resp.headers['Referrer-Policy'] = 'same-origin'
        resp.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "frame-ancestors 'none'; form-action 'self'")
        if request.path.startswith('/api/') or request.path in ('/', '/login', '/dashboard'):
            resp.headers['Cache-Control'] = 'no-store'
        return resp

    return app
