import random
import re
from datetime import datetime, date, timedelta

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash,
    session, send_file, g, current_app
)
from flask_login import login_required, current_user
from sqlalchemy import text

from extensions import limiter
from models import (
    db, Station, Train, TrainClass, TrainStop, Booking, Passenger, Coupon, CouponUsage,
    NotificationLog, SeatHold
)
from routes.helpers import (
    passenger_required, parse_travel_date, train_runs_on_date,
    get_overlapping_occupied_seats, get_availability_summary,
    create_or_refresh_seat_hold, is_chart_prepared,
    promote_waitlist, calc_duration, get_mail_cfg
)
from utils.pnr_generator import generate_pnr
from utils.fare_calculator import calculate_fare, calculate_refund, QUOTA_LABELS
from utils.allocation import allocate_seats
from utils.qr_generator import generate_upi_qr, generate_pnr_qr
from utils.pdf_generator import generate_ticket_pdf
from utils.email_service import send_booking_confirmation, send_cancellation_notification
from utils.ai_engine import find_connecting_routes, predict_wl_confirmation
from utils.live_rail_api import (
    fetch_live_trains_between,
    fetch_live_pnr_status,
    fetch_live_train_schedule,
)

booking_bp = Blueprint("booking", __name__)


def _resolve_station(query_val: str):
    if not query_val:
        return None
    q = query_val.strip()
    if "(" in q and q.endswith(")"):
        code_part = q.split("(")[-1].rstrip(")").strip().upper()
        stn = Station.query.filter_by(code=code_part).first()
        if stn:
            return stn
    stn = Station.query.filter_by(code=q.upper()).first()
    if stn:
        return stn
    return Station.query.filter(Station.name.ilike(f"%{q}%")).first()


FEATURED_STATION_CODES = [
    "NDLS", "MMCT", "HWH", "BSB", "CNB", "LKO", "PNBE", "ADI", "PUNE", "JP",
    "AGC", "GKP", "MAS", "HYB", "SBC", "ASR", "LDH", "JUC", "CDG", "UMB",
]


def _estimate_distance_from_duration(duration_str: str) -> int:
    try:
        parts = str(duration_str or "").replace(".", ":").split(":")
        hrs = int(parts[0]) + (int(parts[1]) / 60.0 if len(parts) > 1 else 0.0)
        return max(120, int(round(hrs * 55)))
    except (ValueError, IndexError):
        return 450


def _default_classes_for_train(train_name: str) -> list[tuple[str, int, float, float]]:
    upper = (train_name or "").upper()
    if "SHATABDI" in upper or "VANDE BHARAT" in upper:
        return [("3A", 64, 1.45, 90), ("2A", 46, 2.05, 130), ("1A", 18, 3.25, 200)]
    if "GARIB RATH" in upper:
        return [("3A", 72, 1.15, 65)]
    return [
        ("SL", 72, 0.58, 35),
        ("3A", 64, 1.38, 75),
        ("2A", 46, 1.98, 110),
        ("1A", 18, 3.15, 180),
    ]


def _get_featured_stations():
    featured = Station.query.filter(Station.code.in_(FEATURED_STATION_CODES)).order_by(Station.name).all()
    return featured if featured else Station.query.order_by(Station.name).limit(20).all()


@booking_bp.route("/")
def index():
    stations = _get_featured_stations()
    today_dt = date.today()
    today = today_dt.isoformat()
    tomorrow = (today_dt + timedelta(days=1)).isoformat()
    day_after = (today_dt + timedelta(days=2)).isoformat()
    featured_trains = Train.query.filter_by(is_active=True).order_by(Train.number).limit(4).all()
    return render_template(
        "index.html",
        stations=stations,
        today=today,
        tomorrow=tomorrow,
        day_after=day_after,
        featured_trains=featured_trains,
    )


@booking_bp.route("/search", methods=["GET"])
def search_trains():
    stations = _get_featured_stations()
    today = date.today().isoformat()
    raw_from = request.args.get("from_station", "").strip()
    raw_to = request.args.get("to_station", "").strip()
    travel_date_str = request.args.get("travel_date", "")
    preferred_class = request.args.get("class_type", "ALL")
    quota = request.args.get("quota", "GN").upper()
    if quota not in QUOTA_LABELS:
        quota = "GN"

    from_stn = _resolve_station(raw_from)
    to_stn = _resolve_station(raw_to)
    from_code = from_stn.code if from_stn else raw_from
    to_code = to_stn.code if to_stn else raw_to
    from_display = f"{from_stn.name} ({from_stn.code})" if from_stn else raw_from
    to_display = f"{to_stn.name} ({to_stn.code})" if to_stn else raw_to

    trains = []
    connecting_routes = []
    live_external_trains = []
    live_api_error = ""
    api_key = current_app.config.get("RAPIDAPI_KEY", "")
    live_api_enabled = bool(api_key)
    searched = False
    from_station_name = from_stn.name if from_stn else ""
    to_station_name = to_stn.name if to_stn else ""

    travel_date_val = parse_travel_date(travel_date_str)
    if raw_from and raw_to and travel_date_val:
        searched = True
        if from_stn and to_stn and from_stn.id == to_stn.id:
            flash("Origin and destination stations must be different.", "warning")
        elif from_stn and to_stn:
            all_trains = Train.query.filter_by(is_active=True).all()
            running_trains = [tr for tr in all_trains if train_runs_on_date(tr.runs_on, travel_date_val)]

            for train in running_trains:
                stops = {s.station_id: s for s in train.stops}
                if from_stn.id in stops and to_stn.id in stops:
                    from_stop = stops[from_stn.id]
                    to_stop = stops[to_stn.id]
                    if from_stop.stop_order < to_stop.stop_order:
                        distance = max(10, to_stop.distance_from_source - from_stop.distance_from_source)
                        dep_time = from_stop.departure_time or from_stop.arrival_time
                        arr_time = to_stop.arrival_time or to_stop.departure_time
                        charted = is_chart_prepared(train.id, travel_date_val)

                        classes = []
                        for tc in train.classes:
                            fare_info = calculate_fare(
                                distance,
                                tc.class_type,
                                train.train_type,
                                custom_base=tc.base_fare,
                                custom_per_km=tc.fare_per_km,
                                quota=quota,
                            )
                            avail_info = get_availability_summary(
                                tc, travel_date_val, train.train_type,
                                from_stop.stop_order, to_stop.stop_order
                            )
                            classes.append({
                                "class_type": tc.class_type,
                                "fare": fare_info["total"],
                                "available": avail_info["available"],
                                "mode": avail_info["mode"],
                                "label": avail_info["label"],
                                "ai_prob": avail_info["ai_prob"],
                            })

                        dur = calc_duration(dep_time, arr_time, from_stop.day, to_stop.day)
                        trains.append({
                            "train": train,
                            "dep_time": dep_time,
                            "arr_time": arr_time,
                            "duration": dur,
                            "distance": distance,
                            "charted": charted,
                            "classes": classes,
                        })

            if not trains:
                connecting_routes = find_connecting_routes(running_trains, from_stn.id, to_stn.id)

        live_from = from_stn.code if from_stn else (from_code.upper() if 2 <= len(from_code) <= 5 and from_code.isalpha() else "")
        live_to = to_stn.code if to_stn else (to_code.upper() if 2 <= len(to_code) <= 5 and to_code.isalpha() else "")
        if live_api_enabled and live_from and live_to and live_from != live_to:
            live_res = fetch_live_trains_between(
                live_from,
                live_to,
                travel_date_str,
                api_key,
                api_host=current_app.config["RAPIDAPI_HOST"],
                trains_path=current_app.config["RAPIDAPI_TRAINS_PATH"],
                timeout=current_app.config["RAPIDAPI_TIMEOUT"],
            )
            local_nums = {t["train"].number for t in trains}
            for lt in live_res["trains"]:
                if lt["number"] in local_nums:
                    continue
                est_dist = _estimate_distance_from_duration(lt.get("duration", ""))
                upper_name = lt.get("name", "").upper()
                t_type = "Rajdhani" if "RAJDHANI" in upper_name else "Shatabdi" if "SHATABDI" in upper_name else "Superfast" if "SUPERFAST" in upper_name or "SF" in upper_name else "Express"
                existing_tr = Train.query.filter_by(number=lt["number"]).first()
                live_classes = []
                for cls_code, seats_cap, per_km, base_f in _default_classes_for_train(lt.get("name", "")):
                    tc_obj = next((c for c in existing_tr.classes if c.class_type == cls_code), None) if existing_tr else None
                    fare_info = calculate_fare(
                        est_dist,
                        cls_code,
                        t_type,
                        custom_base=tc_obj.base_fare if tc_obj else base_f,
                        custom_per_km=tc_obj.fare_per_km if tc_obj else per_km,
                        quota=quota,
                    )
                    if tc_obj and existing_tr and from_stn and to_stn:
                        stops_map = {s.station_id: s for s in existing_tr.stops}
                        if from_stn.id in stops_map and to_stn.id in stops_map and stops_map[from_stn.id].stop_order < stops_map[to_stn.id].stop_order:
                            avail = get_availability_summary(
                                tc_obj, travel_date_val, t_type,
                                stops_map[from_stn.id].stop_order, stops_map[to_stn.id].stop_order,
                            )
                        else:
                            avail = {"available": seats_cap, "mode": "CONFIRMED", "label": f"AVAILABLE {seats_cap}", "ai_prob": {"probability": 100, "label": "Confirmed", "badge": "success"}}
                    else:
                        avail = {"available": seats_cap, "mode": "CONFIRMED", "label": f"AVAILABLE {seats_cap}", "ai_prob": {"probability": 100, "label": "Confirmed", "badge": "success"}}
                    live_classes.append({
                        "class_type": cls_code,
                        "fare": fare_info["total"],
                        "available": avail["available"],
                        "mode": avail["mode"],
                        "label": avail["label"],
                        "ai_prob": avail["ai_prob"],
                    })
                lt_copy = dict(lt)
                lt_copy["train_type"] = t_type
                lt_copy["est_distance"] = est_dist
                lt_copy["classes"] = live_classes
                live_external_trains.append(lt_copy)
            if not live_res["ok"]:
                live_api_error = live_res["error"]

    prev_date = ""
    next_date = ""
    if travel_date_val:
        prev_dt = travel_date_val - timedelta(days=1)
        prev_date = prev_dt.isoformat() if prev_dt >= date.today() else ""
        next_date = (travel_date_val + timedelta(days=1)).isoformat()

    return render_template(
        "passenger/search.html",
        stations=stations,
        trains=trains,
        connecting_routes=connecting_routes,
        live_external_trains=live_external_trains,
        live_api_enabled=live_api_enabled,
        live_api_error=live_api_error,
        searched=searched,
        from_code=from_code,
        to_code=to_code,
        from_display=from_display,
        to_display=to_display,
        travel_date=travel_date_str,
        prev_date=prev_date,
        next_date=next_date,
        from_station_name=from_station_name,
        to_station_name=to_station_name,
        preferred_class=preferred_class,
        quota=quota,
        quota_label=QUOTA_LABELS[quota],
        today=today,
    )


@booking_bp.route("/booking", methods=["POST"])
@passenger_required
def booking_form():
    train_id = request.form.get("train_id", type=int)
    from_code = request.form.get("from_station", "")
    to_code = request.form.get("to_station", "")
    travel_date_str = request.form.get("travel_date", "")
    class_type = request.form.get("class_type", "")
    quota = request.form.get("quota", "GN").upper()
    if quota not in QUOTA_LABELS:
        quota = "GN"

    train = db.session.get(Train, train_id) if train_id else None
    from_station = Station.query.filter_by(code=from_code).first()
    to_station = Station.query.filter_by(code=to_code).first()
    travel_date_val = parse_travel_date(travel_date_str)

    if not all([train, train and train.is_active, from_station, to_station, travel_date_val]):
        flash("Invalid or inactive train selection.", "danger")
        return redirect(url_for("booking.search_trains"))

    stops = {s.station_id: s for s in train.stops}
    if from_station.id not in stops or to_station.id not in stops:
        flash("Selected route is invalid for this train.", "danger")
        return redirect(url_for("booking.search_trains"))

    from_stop = stops[from_station.id]
    to_stop = stops[to_station.id]
    distance = max(10, to_stop.distance_from_source - from_stop.distance_from_source)
    tc = TrainClass.query.filter_by(train_id=train.id, class_type=class_type).first()
    if not tc:
        flash("Selected class is unavailable.", "danger")
        return redirect(url_for("booking.search_trains"))

    avail_info = get_availability_summary(
        tc, travel_date_val, train.train_type, from_stop.stop_order, to_stop.stop_order
    )
    if avail_info["mode"] in ("FULL", "CHARTED"):
        flash(f"Booking closed ({avail_info['label']}) for {class_type} on {travel_date_str}.", "warning")
        return redirect(url_for("booking.search_trains", from_station=from_code, to_station=to_code, travel_date=travel_date_str, quota=quota))

    fare_info = calculate_fare(
        distance, class_type, train.train_type,
        custom_base=tc.base_fare, custom_per_km=tc.fare_per_km, quota=quota
    )

    saved_passengers = []
    if current_user.is_authenticated and hasattr(current_user, "saved_passengers"):
        saved_passengers = current_user.saved_passengers

    return render_template(
        "passenger/booking.html",
        train=train,
        from_station=from_station,
        to_station=to_station,
        travel_date=travel_date_str,
        class_type=class_type,
        quota=quota,
        quota_label=QUOTA_LABELS[quota],
        fare=fare_info["total"],
        fare_info=fare_info,
        distance=distance,
        available_seats=avail_info["available"],
        avail_info=avail_info,
        saved_passengers=saved_passengers,
    )


@booking_bp.route("/book-live-train", methods=["POST"])
@passenger_required
def book_live_train():
    train_number = request.form.get("train_number", "").strip()
    train_name = request.form.get("train_name", "Indian Railways Express").strip()
    runs_on = request.form.get("runs_on", "Daily").strip() or "Daily"
    from_code = request.form.get("from_station", "").strip().upper()
    to_code = request.form.get("to_station", "").strip().upper()
    dep_time = request.form.get("dep_time", "08:00").strip()
    arr_time = request.form.get("arr_time", "18:00").strip()
    est_distance = request.form.get("est_distance", type=int) or 450
    travel_date_str = request.form.get("travel_date", "")
    class_type = request.form.get("class_type", "3A").strip()
    quota = request.form.get("quota", "GN").upper()
    if quota not in QUOTA_LABELS:
        quota = "GN"

    from_station = Station.query.filter_by(code=from_code).first()
    to_station = Station.query.filter_by(code=to_code).first()

    # Self-heal / auto-register station if not yet present in database
    if not from_station and from_code:
        from_station = Station(code=from_code, name=from_code, zone="IR")
        db.session.add(from_station)
        db.session.flush()
    if not to_station and to_code:
        to_station = Station(code=to_code, name=to_code, zone="IR")
        db.session.add(to_station)
        db.session.flush()

    travel_date_val = parse_travel_date(travel_date_str)
    if not all([train_number, from_station, to_station, travel_date_val]):
        flash("Invalid live train or station selection.", "danger")
        return redirect(url_for("booking.search_trains"))

    train = Train.query.filter_by(number=train_number).first()
    if not train:
        upper_name = train_name.upper()
        t_type = "Rajdhani" if "RAJDHANI" in upper_name else "Shatabdi" if "SHATABDI" in upper_name else "Superfast" if "SUPERFAST" in upper_name or "SF" in upper_name else "Express"
        train = Train(
            number=train_number[:10],
            name=train_name[:120],
            train_type=t_type,
            runs_on=runs_on[:40],
            is_active=True,
        )
        db.session.add(train)
        db.session.flush()
        for cls_code, cap, per_km, base_f in _default_classes_for_train(train_name):
            db.session.add(TrainClass(
                train_id=train.id,
                class_type=cls_code,
                total_seats=cap,
                available_seats=cap,
                fare_per_km=per_km,
                base_fare=base_f,
            ))

    stops = {s.station_id: s for s in train.stops}
    if from_station.id not in stops or to_station.id not in stops or stops[from_station.id].stop_order >= stops[to_station.id].stop_order:
        max_order = max((s.stop_order for s in train.stops), default=0)
        max_dist = max((s.distance_from_source for s in train.stops), default=0)
        if from_station.id not in stops:
            max_order += 1
            db.session.add(TrainStop(
                train_id=train.id,
                station_id=from_station.id,
                stop_order=max_order,
                arrival_time=dep_time,
                departure_time=dep_time,
                day=1,
                distance_from_source=max_dist,
            ))
        if to_station.id not in stops:
            max_order += 1
            db.session.add(TrainStop(
                train_id=train.id,
                station_id=to_station.id,
                stop_order=max_order,
                arrival_time=arr_time,
                departure_time=arr_time,
                day=2 if arr_time < dep_time else 1,
                distance_from_source=max_dist + est_distance,
            ))

    db.session.commit()
    stops = {s.station_id: s for s in train.stops}
    from_stop = stops[from_station.id]
    to_stop = stops[to_station.id]
    distance = max(10, to_stop.distance_from_source - from_stop.distance_from_source)
    tc = TrainClass.query.filter_by(train_id=train.id, class_type=class_type).first()
    if not tc:
        flash("Selected class is unavailable.", "danger")
        return redirect(url_for("booking.search_trains"))

    avail_info = get_availability_summary(
        tc, travel_date_val, train.train_type, from_stop.stop_order, to_stop.stop_order
    )
    if avail_info["mode"] in ("FULL", "CHARTED"):
        flash(f"Booking closed ({avail_info['label']}) for {class_type} on {travel_date_str}.", "warning")
        return redirect(url_for("booking.search_trains", from_station=from_code, to_station=to_code, travel_date=travel_date_str, quota=quota))

    fare_info = calculate_fare(
        distance, class_type, train.train_type,
        custom_base=tc.base_fare, custom_per_km=tc.fare_per_km, quota=quota
    )
    saved_passengers = current_user.saved_passengers if hasattr(current_user, "saved_passengers") else []

    return render_template(
        "passenger/booking.html",
        train=train,
        from_station=from_station,
        to_station=to_station,
        travel_date=travel_date_str,
        class_type=class_type,
        quota=quota,
        quota_label=QUOTA_LABELS[quota],
        fare=fare_info["total"],
        fare_info=fare_info,
        distance=distance,
        available_seats=avail_info["available"],
        avail_info=avail_info,
        saved_passengers=saved_passengers,
    )


@booking_bp.route("/process-booking", methods=["POST"])
@passenger_required
def process_booking():
    train_id = request.form.get("train_id", type=int)
    from_code = request.form.get("from_station", "")
    to_code = request.form.get("to_station", "")
    travel_date_str = request.form.get("travel_date", "")
    class_type = request.form.get("class_type", "")
    quota = request.form.get("quota", "GN").upper()
    if quota not in QUOTA_LABELS:
        quota = "GN"

    train = db.session.get(Train, train_id) if train_id else None
    from_station = Station.query.filter_by(code=from_code).first()
    to_station = Station.query.filter_by(code=to_code).first()
    tc = TrainClass.query.filter_by(train_id=train_id, class_type=class_type).first() if train else None
    travel_date_val = parse_travel_date(travel_date_str)

    if not all([train, from_station, to_station, tc, travel_date_val]):
        flash("Invalid booking request.", "danger")
        return redirect(url_for("booking.search_trains"))

    passengers = []
    for i in range(1, 7):
        name = request.form.get(f"pax_name_{i}")
        if not name or not name.strip():
            continue
        passengers.append({
            "name": name.strip(),
            "age": int(request.form.get(f"pax_age_{i}", 25)),
            "gender": request.form.get(f"pax_gender_{i}", "Male"),
            "berth_preference": request.form.get(f"pax_berth_{i}", "No Preference"),
        })

    if not passengers:
        flash("Please add at least one passenger.", "danger")
        return redirect(url_for("booking.search_trains"))

    # Enforce IRCTC Quota eligibility rules
    if quota == "LD":
        has_eligible_female = any(p["gender"] == "Female" or p["age"] < 12 for p in passengers)
        if not has_eligible_female or any(p["gender"] == "Male" and p["age"] >= 12 for p in passengers):
            flash("Ladies Quota (LD) is restricted to Female passengers (and children under 12).", "warning")
            return redirect(url_for("booking.search_trains", from_station=from_code, to_station=to_code, travel_date=travel_date_str, quota=quota))
    elif quota == "SS":
        has_senior = any((p["gender"] == "Female" and p["age"] >= 58) or (p["age"] >= 60) for p in passengers)
        if not has_senior:
            flash("Senior Citizen Quota (SS) requires at least one passenger aged 60+ (or 58+ Female).", "warning")
            return redirect(url_for("booking.search_trains", from_station=from_code, to_station=to_code, travel_date=travel_date_str, quota=quota))

    stops = {s.station_id: s for s in train.stops}
    from_stop = stops[from_station.id]
    to_stop = stops[to_station.id]
    avail_info = get_availability_summary(
        tc, travel_date_val, train.train_type, from_stop.stop_order, to_stop.stop_order
    )
    if avail_info["mode"] in ("FULL", "CHARTED") or len(passengers) > avail_info["available"]:
        flash(f"Only {avail_info['available']} slot(s) remaining ({avail_info['label']}) for {travel_date_str}.", "danger")
        return redirect(url_for("booking.search_trains", from_station=from_code, to_station=to_code, travel_date=travel_date_str, quota=quota))

    distance = max(10, to_stop.distance_from_source - from_stop.distance_from_source)
    fare_info = calculate_fare(
        distance, class_type, train.train_type,
        custom_base=tc.base_fare, custom_per_km=tc.fare_per_km, quota=quota
    )
    fare_per_person = fare_info["total"]
    total_fare = round(fare_per_person * len(passengers), 2)

    session_id = str(random.randint(100000, 999999))
    txn_ref = f"TXN{random.randint(100000000, 999999999)}"

    # Create 7-minute SeatHold in DB so other users see live held inventory
    hold_expires_at = create_or_refresh_seat_hold(
        session_id=session_id,
        user_id=current_user.id,
        train_id=train.id,
        travel_date_val=travel_date_val,
        class_type=class_type,
        from_stop_order=from_stop.stop_order,
        to_stop_order=to_stop.stop_order,
        num_seats=len(passengers),
        minutes=7,
    )
    hold_seconds = max(60, int((hold_expires_at - datetime.utcnow()).total_seconds()))

    booking_data = {
        "session_id": session_id,
        "txn_ref": txn_ref,
        "train_id": train.id,
        "train_number": train.number,
        "train_name": train.name,
        "from_station": f"{from_station.name} ({from_station.code})",
        "from_code": from_code,
        "to_station": f"{to_station.name} ({to_station.code})",
        "to_code": to_code,
        "from_stop_order": from_stop.stop_order,
        "to_stop_order": to_stop.stop_order,
        "travel_date": travel_date_str,
        "class_type": class_type,
        "quota": quota,
        "quota_label": QUOTA_LABELS[quota],
        "distance": distance,
        "fare_per_person": fare_per_person,
        "tatkal_charge": fare_info["tatkal_charge"],
        "passengers": passengers,
        "total_fare": total_fare,
        "discount_amount": 0.0,
        "coupon_code": "",
        "final_amount": total_fare,
        "hold_expires_ts": int(hold_expires_at.timestamp()),
        "contact_email": request.form.get("contact_email", current_user.email).strip(),
        "contact_mobile": request.form.get("contact_mobile", current_user.mobile).strip(),
    }

    checkouts = session.get("checkouts", {})
    if len(checkouts) >= 5:
        oldest = next(iter(checkouts))
        checkouts.pop(oldest, None)
    checkouts[session_id] = booking_data
    session["checkouts"] = checkouts
    session.modified = True

    qr_code = generate_upi_qr(
        upi_id=current_app.config["UPI_ID"],
        payee_name=current_app.config["UPI_PAYEE_NAME"],
        amount=total_fare,
        transaction_note=f"RailEase {txn_ref}",
    )

    return render_template(
        "passenger/payment.html",
        booking_data=booking_data,
        qr_code=qr_code,
        session_id=session_id,
        hold_seconds=hold_seconds,
        upi_id=current_app.config["UPI_ID"],
    )


@booking_bp.route("/release-hold", methods=["POST"])
@passenger_required
def release_hold():
    session_id = request.form.get("booking_session", "").strip()
    checkouts = session.get("checkouts", {})
    checkouts.pop(session_id, None)
    session["checkouts"] = checkouts
    session.modified = True

    hold = SeatHold.query.filter_by(session_id=session_id, user_id=current_user.id).first()
    if hold:
        db.session.delete(hold)
        db.session.commit()

    flash("Checkout cancelled and held seats were released immediately.", "info")
    return redirect(url_for("booking.search_trains"))


@booking_bp.route("/apply-coupon", methods=["POST"])
@passenger_required
def apply_coupon():
    session_id = request.form.get("booking_session", "").strip()
    checkouts = session.get("checkouts", {})
    booking_data = checkouts.get(session_id)

    if not booking_data:
        flash("Checkout session expired or invalid. Please search again.", "warning")
        return redirect(url_for("booking.search_trains"))

    hold = SeatHold.query.filter_by(session_id=session_id).first()
    hold_seconds = max(0, int((hold.expires_at - datetime.utcnow()).total_seconds())) if hold else 0

    if booking_data.get("quota") == "TQ":
        flash("Promo coupons are not applicable on Tatkal (TQ) quota bookings.", "warning")
    else:
        coupon_code = request.form.get("coupon_code", "").strip().upper()
        coupon = Coupon.query.filter_by(code=coupon_code, is_active=True).first()
        if not coupon:
            flash("Invalid or expired coupon code.", "danger")
        elif coupon.used_count >= coupon.max_uses:
            flash("Coupon usage limit reached.", "danger")
        else:
            user_uses = CouponUsage.query.filter_by(coupon_id=coupon.id, user_id=current_user.id).count()
            if user_uses >= (coupon.per_user_limit or 1):
                flash(f"You have already used coupon {coupon_code} the maximum number of times.", "warning")
            else:
                discount = min(
                    round(booking_data["total_fare"] * coupon.discount_percent / 100, 2),
                    coupon.max_discount,
                )
                booking_data["discount_amount"] = discount
                booking_data["coupon_code"] = coupon_code
                booking_data["final_amount"] = round(max(0.0, booking_data["total_fare"] - discount), 2)
                checkouts[session_id] = booking_data
                session["checkouts"] = checkouts
                session.modified = True
                flash(f"Coupon {coupon_code} applied! You saved ₹{discount:.2f}", "success")

    qr_code = generate_upi_qr(
        upi_id=current_app.config["UPI_ID"],
        payee_name=current_app.config["UPI_PAYEE_NAME"],
        amount=booking_data["final_amount"],
        transaction_note=f"RailEase {booking_data['txn_ref']}",
    )

    return render_template(
        "passenger/payment.html",
        booking_data=booking_data,
        qr_code=qr_code,
        session_id=session_id,
        hold_seconds=hold_seconds,
        upi_id=current_app.config["UPI_ID"],
    )


@booking_bp.route("/confirm-payment", methods=["POST"])
@passenger_required
def confirm_payment():
    session_id = request.form.get("booking_session", "").strip()
    checkouts = session.get("checkouts", {})
    booking_data = checkouts.get(session_id)

    if not booking_data:
        flash("Checkout session expired or mismatched. Please start a fresh search.", "warning")
        return redirect(url_for("booking.search_trains"))

    # Verify temporary SeatHold has not expired
    hold = SeatHold.query.filter_by(session_id=session_id, user_id=current_user.id).first()
    if not hold or hold.expires_at <= datetime.utcnow():
        if hold:
            db.session.delete(hold)
            db.session.commit()
        checkouts.pop(session_id, None)
        session["checkouts"] = checkouts
        flash("Your 7-minute seat hold expired and seats were released. Please search and try again.", "danger")
        return redirect(url_for("booking.search_trains"))

    payment_method = request.form.get("payment_method", "UPI QR").strip() or "UPI QR"
    upi_vpa = request.form.get("upi_vpa", "").strip()
    submitted_txn = request.form.get("payment_txn_id", "").strip() or booking_data["txn_ref"]

    if "VPA" in payment_method:
        if not re.match(r"^[a-zA-Z0-9.\-_]{2,}@[a-zA-Z]{2,}$", upi_vpa):
            flash("Invalid UPI ID / VPA format.", "danger")
            qr_code = generate_upi_qr(
                upi_id=current_app.config["UPI_ID"],
                payee_name=current_app.config["UPI_PAYEE_NAME"],
                amount=booking_data["final_amount"],
                transaction_note=f"RailEase {booking_data['txn_ref']}",
            )
            hold_seconds = max(0, int((hold.expires_at - datetime.utcnow()).total_seconds()))
            return render_template(
                "passenger/payment.html",
                booking_data=booking_data,
                qr_code=qr_code,
                session_id=session_id,
                hold_seconds=hold_seconds,
                upi_id=current_app.config["UPI_ID"],
            )
        payment_method = f"UPI VPA ({upi_vpa})"

    if len(submitted_txn) < 6:
        flash("Invalid UPI Transaction / UTR reference.", "danger")
        return redirect(url_for("booking.search_trains"))

    train = db.session.get(Train, booking_data["train_id"])
    from_station = Station.query.filter_by(code=booking_data["from_code"]).first()
    to_station = Station.query.filter_by(code=booking_data["to_code"]).first()
    tc = TrainClass.query.filter_by(train_id=train.id, class_type=booking_data["class_type"]).first() if train else None
    travel_date_val = parse_travel_date(booking_data["travel_date"])

    if not all([train, from_station, to_station, tc, travel_date_val]):
        checkouts.pop(session_id, None)
        session["checkouts"] = checkouts
        flash("Train or class is no longer available.", "danger")
        return redirect(url_for("booking.search_trains"))

    if "sqlite" in current_app.config["SQLALCHEMY_DATABASE_URI"]:
        db.session.execute(text("BEGIN IMMEDIATE"))

    avail_info = get_availability_summary(
        tc, travel_date_val, train.train_type,
        booking_data["from_stop_order"], booking_data["to_stop_order"],
        exclude_session_id=session_id,
    )
    num_pax = len(booking_data["passengers"])
    if avail_info["mode"] in ("FULL", "CHARTED") or num_pax > avail_info["available"]:
        db.session.rollback()
        checkouts.pop(session_id, None)
        session["checkouts"] = checkouts
        flash("Booking closed or seats filled up. Please choose another train or class.", "danger")
        return redirect(url_for("booking.search_trains"))

    zone = from_station.zone if from_station else "NR"
    pnr = generate_pnr(zone)
    while Booking.query.filter_by(pnr=pnr).first():
        pnr = generate_pnr(zone)

    booking_mode = avail_info["mode"]
    booking = Booking(
        pnr=pnr,
        user_id=current_user.id,
        train_id=train.id,
        from_station_id=from_station.id,
        to_station_id=to_station.id,
        from_stop_order=booking_data["from_stop_order"],
        to_stop_order=booking_data["to_stop_order"],
        travel_date=travel_date_val,
        class_type=booking_data["class_type"],
        quota=booking_data.get("quota", "GN"),
        total_fare=booking_data["total_fare"],
        discount_amount=booking_data["discount_amount"],
        coupon_code=booking_data.get("coupon_code", ""),
        final_amount=booking_data["final_amount"],
        payment_status="PAID",
        booking_status=booking_mode,
        payment_method=payment_method[:60],
        payment_txn_id=submitted_txn[:40],
        contact_email=booking_data.get("contact_email", current_user.email),
        contact_mobile=booking_data.get("contact_mobile", current_user.mobile),
    )
    db.session.add(booking)
    db.session.flush()

    passengers_created = []
    if booking_mode == "CONFIRMED":
        occupied_seats = get_overlapping_occupied_seats(
            train.id, travel_date_val, booking_data["class_type"],
            booking_data["from_stop_order"], booking_data["to_stop_order"]
        )
        preferences = [p.get("berth_preference", "No Preference") for p in booking_data["passengers"]]
        ages = [p.get("age", 30) for p in booking_data["passengers"]]
        allocations = allocate_seats(
            booking_data["class_type"], num_pax,
            occupied_seats=occupied_seats, preferences=preferences, ages=ages
        )
        for i, pax_data in enumerate(booking_data["passengers"]):
            alloc = allocations[i]
            pax = Passenger(
                booking_id=booking.id,
                name=pax_data["name"],
                age=pax_data["age"],
                gender=pax_data["gender"],
                berth_preference=pax_data["berth_preference"],
                coach=alloc["coach"],
                seat_number=alloc["seat_number"],
                berth_type=alloc["berth_type"],
                status="CNF",
            )
            db.session.add(pax)
            passengers_created.append(pax)
    else:
        start_pos = avail_info.get("queue_pos", 1)
        for i, pax_data in enumerate(booking_data["passengers"]):
            pos = start_pos + i
            pax = Passenger(
                booking_id=booking.id,
                name=pax_data["name"],
                age=pax_data["age"],
                gender=pax_data["gender"],
                berth_preference=pax_data["berth_preference"],
                coach=booking_mode,
                seat_number=pos,
                berth_type=f"{booking_mode} Queue #{pos}",
                status=booking_mode,
                rac_wl_number=pos,
            )
            db.session.add(pax)
            passengers_created.append(pax)

    if booking_data.get("coupon_code"):
        coupon = Coupon.query.filter_by(code=booking_data["coupon_code"]).first()
        if coupon:
            coupon.used_count += 1
            db.session.add(CouponUsage(coupon_id=coupon.id, user_id=current_user.id, booking_id=booking.id))

    # Release the temporary SeatHold now that seats are permanently committed
    db.session.delete(hold)

    checkouts.pop(session_id, None)
    session["checkouts"] = checkouts
    session.modified = True

    notification_data = {
        "pnr": pnr,
        "train_number": train.number,
        "train_name": train.name,
        "from_station": f"{from_station.name} ({from_station.code})",
        "to_station": f"{to_station.name} ({to_station.code})",
        "travel_date": booking_data["travel_date"],
        "class_type": f"{booking_data['class_type']} ({booking.quota})",
        "final_amount": booking_data["final_amount"],
        "user_email": booking.contact_email,
        "user_mobile": booking.contact_mobile,
        "passengers": [
            {
                "name": p.name,
                "coach": p.coach,
                "seat_number": p.seat_number,
                "berth_type": p.berth_type,
                "status": p.status,
            }
            for p in passengers_created
        ],
    }
    notification = send_booking_confirmation(notification_data, get_mail_cfg())

    db.session.add(NotificationLog(
        booking_id=booking.id,
        pnr=pnr,
        notif_type="BOOKING_CONFIRMATION",
        recipient_email=notification["email"],
        recipient_mobile=notification["mobile"],
        subject=notification["subject"],
        message_body=notification["body"],
        delivery_status=notification["status"],
    ))
    db.session.commit()

    pnr_qr = generate_pnr_qr(pnr)

    return render_template(
        "passenger/confirmation.html",
        booking=booking,
        train=train,
        from_station=from_station,
        to_station=to_station,
        passengers=passengers_created,
        notification=notification,
        pnr_qr=pnr_qr,
    )


@booking_bp.route("/my-bookings")
@passenger_required
def my_bookings():
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.booked_at.desc()).all()
    wl_predictions = {}
    for b in bookings:
        if b.booking_status in ("RAC", "WL") and b.passengers:
            q_num = b.passengers[0].rac_wl_number or 1
            wl_predictions[b.id] = predict_wl_confirmation(
                b.booking_status, q_num, b.class_type, b.train.train_type, b.travel_date
            )
    return render_template("passenger/my_bookings.html", bookings=bookings, wl_predictions=wl_predictions)


@booking_bp.route("/download-ticket/<int:booking_id>")
@login_required
def download_ticket(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if not g.is_admin and booking.user_id != current_user.id:
        flash("Unauthorized access.", "danger")
        return redirect(url_for("booking.my_bookings"))

    train = booking.train
    from_station = booking.from_station
    to_station = booking.to_station

    stops = {s.station_id: s for s in train.stops}
    distance = 0
    dep_time = ""
    arr_time = ""
    if from_station.id in stops and to_station.id in stops:
        f_stop = stops[from_station.id]
        t_stop = stops[to_station.id]
        distance = max(10, t_stop.distance_from_source - f_stop.distance_from_source)
        dep_time = f_stop.departure_time or f_stop.arrival_time or ""
        arr_time = t_stop.arrival_time or t_stop.departure_time or ""

    tc = TrainClass.query.filter_by(train_id=train.id, class_type=booking.class_type).first()
    fare_info = calculate_fare(
        distance,
        booking.class_type,
        train.train_type,
        custom_base=tc.base_fare if tc else None,
        custom_per_km=tc.fare_per_km if tc else None,
        quota=booking.quota or "GN",
    )

    pdf_data = {
        "pnr": booking.pnr,
        "train_number": train.number,
        "train_name": train.name,
        "from_station": f"{from_station.name} ({from_station.code})",
        "to_station": f"{to_station.name} ({to_station.code})",
        "travel_date": booking.travel_date.isoformat() if hasattr(booking.travel_date, "isoformat") else str(booking.travel_date),
        "departure_time": dep_time,
        "arrival_time": arr_time,
        "class_type": f"{booking.class_type} ({booking.quota or 'GN'})",
        "booking_status": booking.booking_status,
        "payment_method": f"{booking.payment_method} ({booking.payment_txn_id})" if booking.payment_txn_id else booking.payment_method,
        "coupon_code": booking.coupon_code,
        "booked_at": booking.booked_at.strftime("%d-%b-%Y %H:%M") if booking.booked_at else "",
        "passengers": [
            {
                "name": p.name,
                "age": p.age,
                "gender": p.gender,
                "coach": p.coach,
                "seat_number": p.seat_number,
                "berth_type": p.berth_type,
                "status": p.status,
            }
            for p in booking.passengers
        ],
        "fare_breakdown": fare_info,
        "total_fare": booking.total_fare,
        "discount_amount": booking.discount_amount,
        "final_amount": booking.final_amount,
        "user_name": booking.user.full_name,
        "user_email": booking.contact_email or booking.user.email,
        "user_mobile": booking.contact_mobile or booking.user.mobile,
    }

    pdf_buffer = generate_ticket_pdf(pdf_data)
    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"RailEase_ERS_{booking.pnr}.pdf",
    )


@booking_bp.route("/cancel-booking/<int:booking_id>", methods=["POST"])
@passenger_required
def cancel_booking(booking_id):
    booking = db.get_or_404(Booking, booking_id)
    if booking.user_id != current_user.id:
        flash("Unauthorized.", "danger")
        return redirect(url_for("booking.my_bookings"))

    if booking.booking_status == "CANCELLED":
        flash("This booking is already cancelled.", "warning")
        return redirect(url_for("booking.my_bookings"))

    prev_status = booking.booking_status
    refund = calculate_refund(booking.final_amount, booking.class_type, prev_status, booking.quota or "GN")

    booking.booking_status = "CANCELLED"
    booking.payment_status = "REFUNDED"
    booking.refund_amount = refund["refund_amount"]
    booking.clerkage_fee = refund["clerkage_fee"]
    booking.cancelled_at = datetime.utcnow()

    for p in booking.passengers:
        p.status = "CAN"

    notif = send_cancellation_notification(
        {
            "pnr": booking.pnr,
            "user_email": booking.contact_email or current_user.email,
            "user_mobile": booking.contact_mobile or current_user.mobile,
        },
        refund,
        get_mail_cfg(),
    )

    db.session.add(NotificationLog(
        booking_id=booking.id,
        pnr=booking.pnr,
        notif_type="CANCELLATION",
        recipient_email=notif["email"],
        recipient_mobile=notif["mobile"],
        subject=notif["subject"],
        message_body=notif["body"],
        delivery_status=notif["status"],
    ))
    db.session.flush()

    promoted = []
    if prev_status == "CONFIRMED":
        promoted = promote_waitlist(booking.train_id, booking.travel_date, booking.class_type, get_mail_cfg())

    db.session.commit()

    extra = f" Auto-promoted WL/RAC PNR(s): {', '.join(promoted)}." if promoted else ""
    flash(
        f"Booking {booking.pnr} cancelled. Refund of ₹{refund['refund_amount']:.2f} "
        f"(after ₹{refund['clerkage_fee']:.2f} IRCTC clerkage fee) initiated.{extra}",
        "success",
    )
    return redirect(url_for("booking.my_bookings"))


@booking_bp.route("/pnr", methods=["GET", "POST"])
@limiter.limit("30 per minute")
def pnr_enquiry():
    booking = None
    train = None
    from_station = None
    to_station = None
    passengers = []
    wl_pred = None
    live_pnr = None
    live_pnr_error = ""
    api_key = current_app.config.get("RAPIDAPI_KEY", "")
    live_api_enabled = bool(api_key)
    pnr_query = request.form.get("pnr", "").strip() if request.method == "POST" else request.args.get("pnr", "").strip()

    if pnr_query:
        booking = Booking.query.filter_by(pnr=pnr_query).first()
        if booking:
            train = booking.train
            from_station = booking.from_station
            to_station = booking.to_station
            passengers = booking.passengers
            if booking.booking_status in ("RAC", "WL") and passengers:
                q_num = passengers[0].rac_wl_number or 1
                wl_pred = predict_wl_confirmation(
                    booking.booking_status, q_num, booking.class_type, train.train_type, booking.travel_date
                )
        elif live_api_enabled and len(pnr_query) == 10 and pnr_query.isdigit():
            live_res = fetch_live_pnr_status(
                pnr_query,
                api_key,
                api_host=current_app.config["RAPIDAPI_HOST"],
                pnr_path=current_app.config["RAPIDAPI_PNR_PATH"],
                timeout=current_app.config["RAPIDAPI_TIMEOUT"],
            )
            live_pnr = live_res["pnr_data"]
            if not live_res["ok"]:
                live_pnr_error = live_res["error"]

    return render_template(
        "passenger/pnr_status.html",
        booking=booking,
        train=train,
        from_station=from_station,
        to_station=to_station,
        passengers=passengers,
        pnr_query=pnr_query,
        wl_pred=wl_pred,
        live_pnr=live_pnr,
        live_pnr_error=live_pnr_error,
        live_api_enabled=live_api_enabled,
    )


@booking_bp.route("/train-schedule")
@limiter.limit("30 per minute")
def train_schedule():
    train_no = request.args.get("train_no", "").strip()
    local_train = Train.query.filter_by(number=train_no).first() if train_no else None
    live_schedule = None
    live_error = ""
    api_key = current_app.config.get("RAPIDAPI_KEY", "")
    today = date.today().isoformat()

    if api_key and train_no:
        live_res = fetch_live_train_schedule(
            train_no,
            api_key,
            api_host=current_app.config["RAPIDAPI_HOST"],
            timeout=current_app.config["RAPIDAPI_TIMEOUT"],
        )
        live_schedule = live_res["schedule"]
        if not live_res["ok"]:
            live_error = live_res["error"]

    featured_trains = Train.query.filter_by(is_active=True).order_by(Train.number).limit(5).all()

    return render_template(
        "passenger/train_schedule.html",
        train_no=train_no,
        local_train=local_train,
        live_schedule=live_schedule,
        live_error=live_error,
        featured_trains=featured_trains,
        today=today,
    )
