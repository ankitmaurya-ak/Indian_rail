from datetime import datetime, date
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import current_user
from sqlalchemy import case

from models import (
    db, User, Station, Train, TrainStop, TrainClass, Booking, Passenger,
    Grievance, TrainChart, AdminAuditLog, SeatHold
)
from routes.helpers import (
    admin_required, parse_travel_date, is_chart_prepared,
    prepare_train_chart, log_admin_action, get_mail_cfg, purge_expired_holds
)
from utils.allocation import CLASS_CONFIG
from utils.fare_calculator import CLASS_RATES
from utils.ai_engine import generate_demand_insights

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("")
@admin_required
def admin_dashboard():
    total_bookings = Booking.query.count()
    gross_paid = db.session.query(db.func.sum(Booking.final_amount)).filter(
        Booking.payment_status.in_(["PAID", "REFUNDED"])
    ).scalar() or 0
    total_refunds = db.session.query(db.func.sum(Booking.refund_amount)).filter_by(
        payment_status="REFUNDED"
    ).scalar() or 0
    net_revenue = max(0.0, gross_paid - total_refunds)

    active_trains = Train.query.filter_by(is_active=True).count()
    open_grievances = Grievance.query.filter(Grievance.status != "RESOLVED").count()

    stats = {
        "total_bookings": total_bookings,
        "total_revenue": f"{net_revenue:,.2f}",
        "active_trains": active_trains,
        "open_grievances": open_grievances,
    }

    recent_bookings = Booking.query.order_by(Booking.booked_at.desc()).limit(10).all()
    all_bookings = Booking.query.all()
    all_grievances = Grievance.query.all()
    all_trains = Train.query.filter_by(is_active=True).all()
    ai_insights = generate_demand_insights(all_bookings, all_grievances, all_trains)

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_bookings=recent_bookings,
        ai_insights=ai_insights,
    )


@admin_bp.route("/trains")
@admin_required
def admin_trains():
    trains = Train.query.order_by(Train.number).all()
    stations = Station.query.order_by(Station.name).all()
    return render_template("admin/trains.html", trains=trains, stations=stations)


@admin_bp.route("/trains/add", methods=["POST"])
@admin_required
def add_train():
    number = request.form.get("number", "").strip()
    name = request.form.get("name", "").strip()
    train_type = request.form.get("train_type", "Superfast")
    runs_on = request.form.get("runs_on", "Daily").strip()
    source_code = request.form.get("source_station")
    dest_code = request.form.get("dest_station")
    dep_time = request.form.get("dep_time")
    arr_time = request.form.get("arr_time")
    distance = int(request.form.get("distance", 0))
    classes = request.form.getlist("classes")

    if Train.query.filter_by(number=number).first():
        flash(f"Train {number} already exists.", "danger")
        return redirect(url_for("admin.admin_trains"))

    source = Station.query.filter_by(code=source_code).first()
    dest = Station.query.filter_by(code=dest_code).first()
    if not source or not dest or source.id == dest.id:
        flash("Please choose different valid source and destination stations.", "danger")
        return redirect(url_for("admin.admin_trains"))

    train = Train(number=number, name=name, train_type=train_type, runs_on=runs_on, is_active=True)
    db.session.add(train)
    db.session.flush()

    db.session.add(TrainStop(
        train_id=train.id, station_id=source.id, stop_order=1,
        departure_time=dep_time, day=1, distance_from_source=0,
    ))
    db.session.add(TrainStop(
        train_id=train.id, station_id=dest.id, stop_order=2,
        arrival_time=arr_time, day=1, distance_from_source=distance,
    ))

    for cls in classes:
        cfg = CLASS_CONFIG.get(cls)
        rates = CLASS_RATES.get(cls)
        if cfg and rates:
            total = cfg["num_coaches"] * cfg["berths_per_coach"]
            db.session.add(TrainClass(
                train_id=train.id,
                class_type=cls,
                total_seats=total,
                available_seats=total,
                fare_per_km=rates["per_km"],
                base_fare=rates["base"],
            ))

    log_admin_action(current_user._get_current_object(), "ADD_TRAIN", f"{number} {name}", f"{source.code}->{dest.code}, {runs_on}")
    db.session.commit()
    flash(f"Train {number} — {name} added successfully!", "success")
    return redirect(url_for("admin.admin_trains"))


@admin_bp.route("/trains/edit/<int:train_id>", methods=["GET", "POST"])
@admin_required
def edit_train(train_id):
    train = db.get_or_404(Train, train_id)
    stations = Station.query.order_by(Station.name).all()

    if request.method == "POST":
        action = request.form.get("action")

        if action == "update_timetable":
            train.name = request.form.get("name", train.name).strip()
            train.train_type = request.form.get("train_type", train.train_type)
            train.runs_on = request.form.get("runs_on", train.runs_on).strip()

            for stop_id_str in request.form.getlist("stop_id"):
                stop = db.session.get(TrainStop, int(stop_id_str))
                if stop and stop.train_id == train.id:
                    arr_val = request.form.get(f"arrival_{stop.id}", "").strip()
                    dep_val = request.form.get(f"departure_{stop.id}", "").strip()
                    stop.arrival_time = arr_val if arr_val else None
                    stop.departure_time = dep_val if dep_val else None
                    stop.day = int(request.form.get(f"day_{stop.id}", stop.day))
                    stop.distance_from_source = int(request.form.get(f"distance_{stop.id}", stop.distance_from_source))

            log_admin_action(current_user._get_current_object(), "UPDATE_TIMETABLE", f"Train {train.number}", f"Name={train.name}, Runs={train.runs_on}")
            db.session.commit()
            flash(f"Timetable updated for Train {train.number}.", "success")

        elif action == "add_stop":
            stn_code = request.form.get("station_code")
            stn = Station.query.filter_by(code=stn_code).first()
            if not stn:
                flash("Invalid station selected.", "danger")
            elif TrainStop.query.filter_by(train_id=train.id, station_id=stn.id).first():
                flash(f"Station {stn.code} is already on this train's route.", "warning")
            else:
                arr_val = request.form.get("arrival_time", "").strip()
                dep_val = request.form.get("departure_time", "").strip()
                db.session.add(TrainStop(
                    train_id=train.id,
                    station_id=stn.id,
                    stop_order=int(request.form.get("stop_order", len(train.stops) + 1)),
                    arrival_time=arr_val if arr_val else None,
                    departure_time=dep_val if dep_val else None,
                    day=int(request.form.get("day", 1)),
                    distance_from_source=int(request.form.get("distance", 0)),
                ))
                log_admin_action(current_user._get_current_object(), "ADD_STOP", f"Train {train.number}", f"Added {stn.code}")
                db.session.commit()
                flash(f"Added stop {stn.name} ({stn.code}) to Train {train.number}.", "success")

        elif action == "update_fares":
            for cls_id_str in request.form.getlist("class_id"):
                tc = db.session.get(TrainClass, int(cls_id_str))
                if tc and tc.train_id == train.id:
                    tc.base_fare = float(request.form.get(f"base_fare_{tc.id}", tc.base_fare))
                    tc.fare_per_km = float(request.form.get(f"fare_per_km_{tc.id}", tc.fare_per_km))
                    tc.total_seats = int(request.form.get(f"total_seats_{tc.id}", tc.total_seats))
                    tc.available_seats = int(request.form.get(f"available_seats_{tc.id}", tc.available_seats))

            log_admin_action(current_user._get_current_object(), "UPDATE_FARES", f"Train {train.number}", "Adjusted class fares/inventory")
            db.session.commit()
            flash(f"Class fares & seat inventory updated for Train {train.number}.", "success")

        return redirect(url_for("admin.edit_train", train_id=train.id))

    return render_template("admin/edit_train.html", train=train, stations=stations)


@admin_bp.route("/trains/toggle/<int:train_id>", methods=["POST"])
@admin_required
def toggle_train(train_id):
    train = db.get_or_404(Train, train_id)
    train.is_active = not train.is_active
    status = "activated" if train.is_active else "marked cancelled/inactive"
    log_admin_action(current_user._get_current_object(), "TOGGLE_TRAIN", f"Train {train.number}", status)
    db.session.commit()
    flash(f"Train {train.number} {status}.", "success")
    return redirect(url_for("admin.admin_trains"))


@admin_bp.route("/trains/delete/<int:train_id>", methods=["POST"])
@admin_required
def delete_train(train_id):
    train = db.get_or_404(Train, train_id)
    active_bookings = Booking.query.filter(
        Booking.train_id == train.id,
        Booking.booking_status.in_(["CONFIRMED", "RAC", "WL"]),
    ).count()
    if active_bookings > 0:
        flash(
            f"Cannot delete Train {train.number}: {active_bookings} active booking(s) exist. "
            "Mark it Cancelled/Inactive instead.",
            "warning",
        )
        return redirect(url_for("admin.admin_trains"))

    old_bookings = Booking.query.filter_by(train_id=train.id).all()
    for b in old_bookings:
        Grievance.query.filter_by(booking_id=b.id).update({"booking_id": None})
        db.session.delete(b)

    TrainChart.query.filter_by(train_id=train.id).delete()
    SeatHold.query.filter_by(train_id=train.id).delete()
    TrainStop.query.filter_by(train_id=train.id).delete()
    TrainClass.query.filter_by(train_id=train.id).delete()
    log_admin_action(current_user._get_current_object(), "DELETE_TRAIN", f"Train {train.number}", train.name)
    db.session.delete(train)
    db.session.commit()
    flash(f"Train {train.number} removed from fleet.", "success")
    return redirect(url_for("admin.admin_trains"))


@admin_bp.route("/charts", methods=["GET", "POST"])
@admin_required
def admin_charts():
    trains = Train.query.filter_by(is_active=True).order_by(Train.number).all()
    today_str = date.today().isoformat()

    if request.method == "POST":
        train_id = request.form.get("train_id", type=int)
        travel_date_str = request.form.get("travel_date", "")
        train = db.session.get(Train, train_id) if train_id else None
        travel_date_val = parse_travel_date(travel_date_str)

        if not train or not travel_date_val:
            flash("Please choose a valid train and date.", "danger")
            return redirect(url_for("admin.admin_charts"))

        if is_chart_prepared(train.id, travel_date_val):
            flash(f"Final chart for {train.number} on {travel_date_str} is already prepared.", "warning")
            return redirect(url_for("admin.admin_charts"))

        admin_user = current_user._get_current_object()
        res = prepare_train_chart(train, travel_date_val, admin_user.username, get_mail_cfg())
        log_admin_action(
            admin_user,
            "PREPARE_CHART",
            f"Train {train.number} ({travel_date_str})",
            f"Promoted={res['promoted']}, RAC={res['rac_assigned']}, WL_Refunded={res['wl_refunded']}",
        )
        db.session.commit()
        flash(
            f"Chart prepared for {train.number} ({travel_date_str}): "
            f"{res['promoted']} promoted to CNF, {res['rac_assigned']} RAC assigned, {res['wl_refunded']} WL full-refunded.",
            "success",
        )
        return redirect(url_for("admin.admin_charts"))

    purge_expired_holds()
    db.session.commit()
    charts = TrainChart.query.order_by(TrainChart.prepared_at.desc()).limit(25).all()
    active_holds = SeatHold.query.order_by(SeatHold.expires_at.asc()).all()
    audit_logs = AdminAuditLog.query.order_by(AdminAuditLog.created_at.desc()).limit(30).all()
    return render_template(
        "admin/charts.html",
        trains=trains,
        today=today_str,
        charts=charts,
        active_holds=active_holds,
        audit_logs=audit_logs,
    )


@admin_bp.route("/reservations")
@admin_required
def admin_reservations():
    bookings = Booking.query.order_by(Booking.booked_at.desc()).all()
    return render_template("admin/reservations.html", bookings=bookings)


@admin_bp.route("/revenue")
@admin_required
def admin_revenue():
    total_bookings = Booking.query.filter(Booking.payment_status.in_(["PAID", "REFUNDED"])).count()
    gross_collections = db.session.query(db.func.sum(Booking.final_amount)).filter(
        Booking.payment_status.in_(["PAID", "REFUNDED"])
    ).scalar() or 0
    refunded_amount = db.session.query(db.func.sum(Booking.refund_amount)).filter_by(
        payment_status="REFUNDED"
    ).scalar() or 0
    clerkage_retained = db.session.query(db.func.sum(Booking.clerkage_fee)).filter_by(
        payment_status="REFUNDED"
    ).scalar() or 0
    net_revenue = max(0.0, gross_collections - refunded_amount)

    confirmed = Booking.query.filter_by(booking_status="CONFIRMED").count()
    cancelled = Booking.query.filter_by(booking_status="CANCELLED").count()
    total_passengers = Passenger.query.count()
    total_users = User.query.count()
    avg_ticket = round(gross_collections / max(total_bookings, 1), 2)

    stats = {
        "total_bookings": total_bookings,
        "total_revenue": f"{net_revenue:,.2f}",
        "gross_collections": f"{gross_collections:,.2f}",
        "refunded_amount": f"{refunded_amount:,.2f}",
        "clerkage_retained": f"{clerkage_retained:,.2f}",
        "confirmed_bookings": confirmed,
        "cancelled_bookings": cancelled,
        "total_passengers": total_passengers,
        "total_users": total_users,
        "avg_ticket": f"{avg_ticket:,.2f}",
    }

    active_total = db.session.query(db.func.sum(Booking.final_amount)).filter_by(payment_status="PAID").scalar() or 0
    class_revenue = {}
    for cls in ["SL", "3A", "2A", "1A"]:
        revenue = db.session.query(db.func.sum(Booking.final_amount)).filter_by(
            class_type=cls, payment_status="PAID"
        ).scalar() or 0
        count = Booking.query.filter_by(class_type=cls, payment_status="PAID").count()
        class_revenue[cls] = {
            "revenue": f"{revenue:,.2f}",
            "count": count,
            "percent": round(revenue / max(float(active_total), 1) * 100, 1) if active_total else 0,
        }

    train_revenue = []
    for t in Train.query.all():
        rev = db.session.query(db.func.sum(Booking.final_amount)).filter_by(
            train_id=t.id, payment_status="PAID"
        ).scalar() or 0
        cnt = Booking.query.filter_by(train_id=t.id, payment_status="PAID").count()
        if cnt > 0:
            train_revenue.append({
                "number": t.number,
                "name": t.name,
                "revenue": f"{rev:,.2f}",
                "count": cnt,
            })
    train_revenue.sort(key=lambda x: float(x["revenue"].replace(",", "")), reverse=True)
    train_revenue = train_revenue[:5]

    ai_insights = generate_demand_insights(Booking.query.all(), Grievance.query.all(), Train.query.all())

    return render_template(
        "admin/revenue.html",
        stats=stats,
        class_revenue=class_revenue,
        train_revenue=train_revenue,
        ai_insights=ai_insights,
    )


@admin_bp.route("/grievances")
@admin_required
def admin_grievances():
    priority_rank = case(
        (Grievance.ai_priority == "CRITICAL", 1),
        (Grievance.ai_priority == "HIGH", 2),
        (Grievance.ai_priority == "NORMAL", 3),
        else_=4,
    )
    grievances = Grievance.query.order_by(priority_rank, Grievance.created_at.desc()).all()
    stats = {
        "open": Grievance.query.filter_by(status="OPEN").count(),
        "in_progress": Grievance.query.filter_by(status="IN_PROGRESS").count(),
        "resolved": Grievance.query.filter_by(status="RESOLVED").count(),
        "critical": Grievance.query.filter(Grievance.ai_priority == "CRITICAL", Grievance.status != "RESOLVED").count(),
    }
    return render_template("admin/grievances.html", grievances=grievances, stats=stats)


@admin_bp.route("/grievances/update/<int:grievance_id>", methods=["POST"])
@admin_required
def update_grievance(grievance_id):
    grievance = db.get_or_404(Grievance, grievance_id)
    grievance.status = request.form.get("status", grievance.status)
    grievance.admin_reply = request.form.get("admin_reply", grievance.admin_reply)
    grievance.updated_at = datetime.utcnow()
    log_admin_action(
        current_user._get_current_object(),
        "UPDATE_GRIEVANCE",
        grievance.reference_code,
        f"Status={grievance.status}",
    )
    db.session.commit()
    flash(f"Grievance {grievance.reference_code} updated to {grievance.status}.", "success")
    return redirect(url_for("admin.admin_grievances"))
