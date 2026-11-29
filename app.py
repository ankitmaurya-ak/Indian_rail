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
            # Auto-seed stations dataset if running fresh (e.g. on Render)
            try:
                if Station.query.count() < 100:
                    data_file = os.path.join(os.path.dirname(__file__), "stations_data.json")
                    if os.path.exists(data_file):
                        import json
                        with open(data_file, "r", encoding="utf-8") as f:
                            sdata = json.load(f)
                        existing_codes = {s.code for s in Station.query.all()}
                        new_stations = []
                        for feat in sdata.get("features", []):
                            props = feat.get("properties") or {}
                            cd = str(props.get("code") or "").strip().upper()[:10]
                            nm = str(props.get("name") or "").strip()[:120]
                            zn = str(props.get("zone") or "IR").strip()[:10] or "IR"
                            st = str(props.get("state") or "").strip()[:60]
                            if cd and nm and cd not in existing_codes:
                                existing_codes.add(cd)
                                new_stations.append(Station(code=cd, name=nm, zone=zn, state=st))
                        if new_stations:
                            db.session.bulk_save_objects(new_stations)
                            db.session.commit()
            except Exception:
                pass

    return application


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config.get("DEBUG", False), port=5000)
