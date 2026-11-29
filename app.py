"""
══════════════════════════════════════════════════════════════════════════════
  RailEase — Comprehensive Indian Railway Reservation & Management System
  Application Entry Point & Blueprint Registry
══════════════════════════════════════════════════════════════════════════════
"""

import os
from flask import Flask, g, flash, redirect, url_for, request
from flask_login import current_user
from flask_wtf.csrf import CSRFError

from config import Config
from extensions import login_manager, csrf, migrate, limiter
from models import db, User, Admin
from routes.auth import auth_bp
from routes.booking import booking_bp
from routes.grievance import grievance_bp
from routes.admin import admin_bp
from routes.api import api_bp


def create_app(config_class=Config) -> Flask:
    application = Flask(__name__)
    application.config.from_object(config_class)

    db.init_app(application)
    login_manager.init_app(application)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"

    csrf.init_app(application)
    migrate.init_app(application, db)
    limiter.init_app(application)

    @login_manager.user_loader
    def load_user(user_id):
        if isinstance(user_id, str) and user_id.startswith("admin_"):
            try:
                admin_id = int(user_id.replace("admin_", ""))
                return db.session.get(Admin, admin_id)
            except ValueError:
                return None
        try:
            return db.session.get(User, int(user_id))
        except (ValueError, TypeError):
            return None

    @application.before_request
    def set_is_admin():
        g.is_admin = (
            isinstance(current_user._get_current_object(), Admin)
            if current_user.is_authenticated
            else False
        )

    @application.context_processor
    def inject_globals():
        return {"is_admin": g.get("is_admin", False)}

    @application.errorhandler(CSRFError)
    def handle_csrf_error(e):
        flash("Security token expired or missing. Please submit the form again.", "warning")
        return redirect(request.referrer or url_for("booking.index"))

    @application.errorhandler(429)
    def handle_rate_limit(e):
        flash("Too many requests. Please wait a moment and try again.", "warning")
        return redirect(request.referrer or url_for("booking.index"))

    application.register_blueprint(auth_bp)
    application.register_blueprint(booking_bp)
    application.register_blueprint(grievance_bp)
    application.register_blueprint(admin_bp)
    application.register_blueprint(api_bp)

    if not os.environ.get("SKIP_CREATE_ALL"):
        with application.app_context():
            db.create_all()

    return application


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", False), port=5000)
