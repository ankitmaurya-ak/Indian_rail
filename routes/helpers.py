import random
from datetime import datetime, date, timedelta
from functools import wraps

from flask import flash, redirect, url_for, session, current_app
from flask_login import current_user, login_required

from models import (
    db, Admin, Booking, Passenger, TrainClass, NotificationLog,
    SeatHold, TrainChart, AdminAuditLog
)
from utils.allocation import allocate_seats, CLASS_CONFIG
from utils.ai_engine import predict_wl_confirmation
from utils.email_service import send_booking_confirmation, send_cancellation_notification


def admin_required(f):
    """Restrict route strictly to authenticated Railway Admin accounts."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not isinstance(current_user._get_current_object(), Admin):
            flash("Authorized Railway Controller / Station Master login required.", "danger")
            return redirect(url_for("auth.admin_login"))
        return f(*args, **kwargs)
    return decorated


def passenger_required(f):
    """Restrict route strictly to authenticated Passenger accounts."""
    @wraps(f)
    @login_required
    def decorated(*args, **kwargs):
        if isinstance(current_user._get_current_object(), Admin):
            flash("Please login with a Passenger account to book or manage personal tickets.", "warning")
            return redirect(url_for("admin.admin_dashboard"))
        return f(*args, **kwargs)
    return decorated


def generate_captcha() -> str:
    """Generate math captcha and persist answer in server session."""
    a = random.randint(2, 20)
    b = random.randint(1, 20)
    session["captcha_expected"] = str(a + b)
    return f"{a} + {b} = ?"


def verify_captcha(submitted: str) -> bool:
    """Verify submitted captcha answer against session."""
    expected = session.pop("captcha_expected", None)
    if expected is None:
        return False
    return (submitted or "").strip() == expected


def parse_travel_date(date_str: str) -> date | None:
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except (ValueError, AttributeError):
        return None


def train_runs_on_date(runs_on: str, travel_date_val: date) -> bool:
    """Check whether train runs on the weekday of travel_date_val."""
    if not runs_on or "daily" in runs_on.lower():
        return True
    day_abbr = travel_date_val.strftime("%a").lower()
    tokens = [t.strip().lower()[:3] for t in runs_on.replace(";", ",").split(",") if t.strip()]
    return day_abbr in tokens


def is_chart_prepared(train_id: int, travel_date_val: date) -> bool:
    return TrainChart.query.filter_by(train_id=train_id, travel_date=travel_date_val).first() is not None


def purge_expired_holds():
    """Remove expired temporary checkout seat holds."""
    now = datetime.utcnow()
    expired = SeatHold.query.filter(SeatHold.expires_at <= now).all()
    if expired:
        for h in expired:
            db.session.delete(h)
        db.session.flush()


def get_active_held_count(
    train_id: int,
    travel_date_val: date,
    class_type: str,
    req_from_order: int = 1,
    req_to_order: int = 99,
    exclude_session_id: str | None = None,
) -> int:
    """Count seats currently temporarily locked by active payment sessions."""
    purge_expired_holds()
    now = datetime.utcnow()
    holds = SeatHold.query.filter(
        SeatHold.train_id == train_id,
        SeatHold.travel_date == travel_date_val,
        SeatHold.class_type == class_type,
        SeatHold.expires_at > now,
    ).all()
    total = 0
    for h in holds:
        if exclude_session_id and h.session_id == exclude_session_id:
            continue
        if max(h.from_stop_order, req_from_order) < min(h.to_stop_order, req_to_order):
            total += h.num_seats
    return total


def create_or_refresh_seat_hold(
    session_id: str,
    user_id: int,
    train_id: int,
    travel_date_val: date,
    class_type: str,
    from_stop_order: int,
    to_stop_order: int,
    num_seats: int,
    minutes: int = 7,
) -> datetime:
    """Lock seats temporarily for 7 minutes during UPI checkout."""
    purge_expired_holds()
    expires_at = datetime.utcnow() + timedelta(minutes=minutes)
    existing = SeatHold.query.filter_by(session_id=session_id).first()
    if existing:
        existing.expires_at = expires_at
        existing.num_seats = num_seats
    else:
        db.session.add(SeatHold(
            session_id=session_id,
            user_id=user_id,
            train_id=train_id,
            travel_date=travel_date_val,
            class_type=class_type,
            from_stop_order=from_stop_order,
            to_stop_order=to_stop_order,
            num_seats=num_seats,
            expires_at=expires_at,
        ))
    db.session.commit()
    return expires_at


def get_overlapping_occupied_seats(
    train_id: int,
    travel_date_val: date,
    class_type: str,
    req_from_order: int = 1,
    req_to_order: int = 99,
) -> set:
    """
    Return set of (coach, seat_number) occupied by CONFIRMED bookings whose
    route segment overlaps [req_from_order, req_to_order).
    """
    rows = (
        db.session.query(Passenger.coach, Passenger.seat_number, Booking.from_stop_order, Booking.to_stop_order)
        .join(Booking, Passenger.booking_id == Booking.id)
        .filter(
            Booking.train_id == train_id,
            Booking.travel_date == travel_date_val,
            Booking.class_type == class_type,
            Booking.booking_status == "CONFIRMED",
            Passenger.status == "CNF",
        )
        .all()
    )
    occupied = set()
    for coach, seat_num, b_from, b_to in rows:
        if coach and seat_num:
            if max(b_from, req_from_order) < min(b_to, req_to_order):
                occupied.add((coach, seat_num))
    return occupied


def get_availability_summary(
    tc: TrainClass,
    travel_date_val: date,
    train_type: str = "Superfast",
    req_from_order: int = 1,
    req_to_order: int = 99,
    exclude_session_id: str | None = None,
) -> dict:
    """Return confirmed seats (accounting for active SeatHolds) or RAC/WL queue status."""
    if is_chart_prepared(tc.train_id, travel_date_val):
        return {
            "mode": "CHARTED",
            "available": 0,
            "label": "CHART PREPARED",
            "ai_prob": {"probability": 0, "label": "Chart Finalized", "badge": "secondary"},
        }

    occupied = get_overlapping_occupied_seats(
        tc.train_id, travel_date_val, tc.class_type, req_from_order, req_to_order
    )
    held_count = get_active_held_count(
        tc.train_id, travel_date_val, tc.class_type, req_from_order, req_to_order,
        exclude_session_id=exclude_session_id,
    )
    pool_limit = min(tc.available_seats, tc.total_seats)
    cnf_avail = max(0, pool_limit - len(occupied) - held_count)

    if cnf_avail > 0:
        return {
            "mode": "CONFIRMED",
            "available": cnf_avail,
            "held": held_count,
            "label": f"AVAILABLE {cnf_avail}",
            "ai_prob": {"probability": 100, "label": "Instant Confirm", "badge": "success"},
        }

    rac_used = (
        db.session.query(Passenger)
        .join(Booking, Passenger.booking_id == Booking.id)
        .filter(
            Booking.train_id == tc.train_id,
            Booking.travel_date == travel_date_val,
            Booking.class_type == tc.class_type,
            Booking.booking_status == "RAC",
            Passenger.status == "RAC",
        )
        .count()
    )
    max_rac = 16
    if rac_used < max_rac:
        pos = rac_used + 1
        return {
            "mode": "RAC",
            "available": max_rac - rac_used,
            "queue_pos": pos,
            "label": f"RAC {pos}",
            "ai_prob": predict_wl_confirmation("RAC", pos, tc.class_type, train_type, travel_date_val),
        }

    wl_used = (
        db.session.query(Passenger)
        .join(Booking, Passenger.booking_id == Booking.id)
        .filter(
            Booking.train_id == tc.train_id,
            Booking.travel_date == travel_date_val,
            Booking.class_type == tc.class_type,
            Booking.booking_status == "WL",
            Passenger.status == "WL",
        )
        .count()
    )
    max_wl = 30
    if wl_used < max_wl:
        pos = wl_used + 1
        return {
            "mode": "WL",
            "available": max_wl - wl_used,
            "queue_pos": pos,
            "label": f"WL {pos}",
            "ai_prob": predict_wl_confirmation("WL", pos, tc.class_type, train_type, travel_date_val),
        }

    return {
        "mode": "FULL",
        "available": 0,
        "label": "REGRET / FULL",
        "ai_prob": {"probability": 0, "label": "Full", "badge": "danger"},
    }


def promote_waitlist(train_id: int, travel_date_val: date, class_type: str, mail_cfg: dict) -> list:
    """Auto-promote earliest RAC/WL booking(s) when confirmed seats open up."""
    tc = TrainClass.query.filter_by(train_id=train_id, class_type=class_type).first()
    if not tc:
        return []

    promoted_pnrs = []
    waiting_bookings = (
        Booking.query.filter(
            Booking.train_id == train_id,
            Booking.travel_date == travel_date_val,
            Booking.class_type == class_type,
            Booking.booking_status.in_(["RAC", "WL"]),
        )
        .order_by(Booking.booked_at.asc())
        .all()
    )

    pool_limit = min(tc.available_seats, tc.total_seats)

    for wb in waiting_bookings:
        occupied = get_overlapping_occupied_seats(
            train_id, travel_date_val, class_type, wb.from_stop_order, wb.to_stop_order
        )
        free_count = max(0, pool_limit - len(occupied))
        if len(wb.passengers) <= free_count:
            prefs = [p.berth_preference for p in wb.passengers]
            ages = [p.age for p in wb.passengers]
            allocs = allocate_seats(
                class_type, len(wb.passengers), occupied_seats=occupied, preferences=prefs, ages=ages
            )
            wb.booking_status = "CONFIRMED"
            for idx, p in enumerate(wb.passengers):
                p.coach = allocs[idx]["coach"]
                p.seat_number = allocs[idx]["seat_number"]
                p.berth_type = allocs[idx]["berth_type"]
                p.status = "CNF"
                p.rac_wl_number = None

            notif = send_booking_confirmation({
                "pnr": wb.pnr,
                "train_number": wb.train.number,
                "train_name": wb.train.name,
                "from_station": f"{wb.from_station.name} ({wb.from_station.code})",
                "to_station": f"{wb.to_station.name} ({wb.to_station.code})",
                "travel_date": wb.travel_date.isoformat(),
                "class_type": wb.class_type,
                "final_amount": wb.final_amount,
                "user_email": wb.contact_email or wb.user.email,
                "user_mobile": wb.contact_mobile or wb.user.mobile,
                "passengers": [
                    {
                        "name": p.name,
                        "coach": p.coach,
                        "seat_number": p.seat_number,
                        "berth_type": p.berth_type,
                        "status": p.status,
                    }
                    for p in wb.passengers
                ],
            }, mail_cfg)
            db.session.add(NotificationLog(
                booking_id=wb.id,
                pnr=wb.pnr,
                notif_type="WAITLIST_PROMOTION",
                recipient_email=notif["email"],
                recipient_mobile=notif["mobile"],
                subject=f"[UPGRADED TO CONFIRMED] PNR {wb.pnr}",
                message_body=notif["body"],
                delivery_status=notif["status"],
            ))
            promoted_pnrs.append(wb.pnr)

    return promoted_pnrs


def prepare_train_chart(train, travel_date_val: date, admin_username: str, mail_cfg: dict) -> dict:
    """
    Execute authentic IRCTC Chart Preparation for a train & date:
    1. Promote any eligible RAC/WL bookings to CONFIRMED.
    2. Assign shared Side Lower seats to remaining RAC passengers.
    3. Auto-cancel & 100% full-refund (0 clerkage) any unconfirmed WL bookings.
    4. Lock the run with a TrainChart record.
    """
    promoted_total = 0
    rac_assigned_total = 0
    wl_refunded_total = 0

    for tc in train.classes:
        promoted = promote_waitlist(train.id, travel_date_val, tc.class_type, mail_cfg)
        promoted_total += len(promoted)

        # Assign remaining RAC passengers to shared Side Lower coach berth
        cfg = CLASS_CONFIG.get(tc.class_type, CLASS_CONFIG["SL"])
        rac_bookings = Booking.query.filter_by(
            train_id=train.id, travel_date=travel_date_val, class_type=tc.class_type, booking_status="RAC"
        ).all()
        for rb in rac_bookings:
            for p in rb.passengers:
                p.coach = f"{cfg['coach_prefix']}1"
                p.berth_type = "Side Lower (RAC Shared)"
                rac_assigned_total += 1

        # Auto-cancel & full-refund unconfirmed WL bookings (Rs. 0 clerkage)
        wl_bookings = Booking.query.filter_by(
            train_id=train.id, travel_date=travel_date_val, class_type=tc.class_type, booking_status="WL"
        ).all()
        for wb in wl_bookings:
            wb.booking_status = "CANCELLED"
            wb.payment_status = "REFUNDED"
            wb.clerkage_fee = 0.0
            wb.refund_amount = wb.final_amount
            wb.cancelled_at = datetime.utcnow()
            for p in wb.passengers:
                p.status = "CAN"

            notif = send_cancellation_notification(
                {
                    "pnr": wb.pnr,
                    "user_email": wb.contact_email or wb.user.email,
                    "user_mobile": wb.contact_mobile or wb.user.mobile,
                },
                {"original_fare": wb.final_amount, "clerkage_fee": 0.0, "refund_amount": wb.final_amount},
                mail_cfg,
            )
            db.session.add(NotificationLog(
                booking_id=wb.id,
                pnr=wb.pnr,
                notif_type="CHART_WL_REFUND",
                recipient_email=notif["email"],
                recipient_mobile=notif["mobile"],
                subject=f"[AUTO-REFUND AFTER CHARTING] PNR {wb.pnr}",
                message_body=notif["body"],
                delivery_status=notif["status"],
            ))
            wl_refunded_total += 1

    chart = TrainChart(
        train_id=train.id,
        travel_date=travel_date_val,
        prepared_by=admin_username,
        promoted_count=promoted_total,
        rac_assigned_count=rac_assigned_total,
        wl_refunded_count=wl_refunded_total,
    )
    db.session.add(chart)
    db.session.commit()

    return {
        "promoted": promoted_total,
        "rac_assigned": rac_assigned_total,
        "wl_refunded": wl_refunded_total,
    }


def log_admin_action(admin_obj, action: str, target: str, details: str = ""):
    db.session.add(AdminAuditLog(
        admin_id=admin_obj.id if admin_obj else None,
        admin_username=admin_obj.username if admin_obj else "system",
        action=action,
        target=target,
        details=details,
    ))


def calc_duration(dep_time, arr_time, dep_day, arr_day):
    try:
        dep = datetime.strptime(dep_time, "%H:%M")
        arr = datetime.strptime(arr_time, "%H:%M")
        diff_minutes = int((arr - dep).total_seconds() // 60) + (arr_day - dep_day) * 24 * 60
        if diff_minutes < 0:
            diff_minutes += 24 * 60
        return f"{diff_minutes // 60}h {diff_minutes % 60}m"
    except (ValueError, TypeError):
        return "—"


def get_mail_cfg() -> dict:
    return {
        "MAIL_SERVER": current_app.config.get("MAIL_SERVER"),
        "MAIL_PORT": current_app.config.get("MAIL_PORT"),
        "MAIL_USE_TLS": current_app.config.get("MAIL_USE_TLS"),
        "MAIL_USERNAME": current_app.config.get("MAIL_USERNAME"),
        "MAIL_PASSWORD": current_app.config.get("MAIL_PASSWORD"),
    }
