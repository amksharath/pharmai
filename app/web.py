"""The pages. They are thin: the data comes from the API with fetch()."""
from flask import Blueprint, current_app, redirect, render_template, url_for

from .auth import user_from_request
from .models import company_name

bp = Blueprint('web', __name__)


@bp.route('/')
def home():
    return redirect(url_for('web.dashboard' if user_from_request() else 'web.login_page'))


@bp.route('/login')
def login_page():
    if user_from_request():
        return redirect(url_for('web.dashboard'))
    return render_template('login.html')


@bp.route('/dashboard')
def dashboard():
    user = user_from_request()
    if user is None:
        return redirect(url_for('web.login_page'))
    return render_template('dashboard.html', user=user.public(),
                           company=company_name())
