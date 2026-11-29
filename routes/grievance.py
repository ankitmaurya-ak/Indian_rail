import random
from flask import Blueprint, render_template, request, redirect, url_for, flash, g
from flask_login import current_user

from models import db, Booking, Grievance
from routes.helpers import passenger_required
from utils.ai_engine import analyze_grievance

grievance_bp = Blueprint("grievance", __name__)


@grievance_bp.route("/railmadad")
def grievance_portal():
    grievances = []
    if current_user.is_authenticated and not g.is_admin:
        grievances = Grievance.query.filter_by(user_id=current_user.id).order_by(Grievance.created_at.desc()).all()

    ref_query = request.args.get("ref", "").strip().upper()
    tracked_grievance = Grievance.query.filter_by(reference_code=ref_query).first() if ref_query else None

    return render_template(
        "passenger/grievance.html",
        grievances=grievances,
        ref_query=ref_query,
        tracked_grievance=tracked_grievance,
    )


@grievance_bp.route("/railmadad/submit", methods=["POST"])
@passenger_required
def submit_grievance():
    category = request.form.get("category", "")
    subject = request.form.get("subject", "").strip()
    description = request.form.get("description", "").strip()
    related_pnr = request.form.get("related_pnr", "").strip()

    ref_code = f"RM-{random.randint(10000, 99999)}"
    while Grievance.query.filter_by(reference_code=ref_code).first():
        ref_code = f"RM-{random.randint(10000, 99999)}"

    booking_id = None
    if related_pnr:
        booking = Booking.query.filter_by(pnr=related_pnr, user_id=current_user.id).first()
        if booking:
            booking_id = booking.id

    ai_triage = analyze_grievance(category, subject, description, related_pnr or None)

    grievance = Grievance(
        reference_code=ref_code,
        user_id=current_user.id,
        booking_id=booking_id,
        category=category,
        subject=subject,
        description=description,
        status="OPEN",
        ai_priority=ai_triage["priority"],
        ai_sentiment=ai_triage["sentiment"],
        ai_suggested_reply=ai_triage["suggested_reply"],
    )
    db.session.add(grievance)
    db.session.commit()

    flash(
        f"Complaint filed! Reference: {ref_code} (AI Priority Triage: {ai_triage['priority']}).",
        "success",
    )
    return redirect(url_for("grievance.grievance_portal"))
