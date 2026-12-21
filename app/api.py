"""General API routes: health and the menu. Module APIs register their own blueprints."""
from flask import Blueprint, current_app, g, jsonify

from .auth import api_login_required
from .menu import build_menu

bp = Blueprint('api', __name__, url_prefix='/api')


@bp.route('/health')
def health():
    return jsonify({'ok': True, 'app': current_app.config['APP_NAME'],
                    'version': current_app.config['VERSION']})


@bp.route('/menu')
@api_login_required
def menu():
    return jsonify({'ok': True, 'menu': build_menu(g.user)})
