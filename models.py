from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


# ── Passenger User ──────────────────────────────────────────────────────────
class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    mobile = db.Column(db.String(15), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    bookings = db.relationship("Booking", backref="user", lazy=True)
    grievances = db.relationship("Grievance", backref="user", lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


# ── Railway Admin / Employee ────────────────────────────────────────────────
class Admin(UserMixin, db.Model):
    __tablename__ = "admins"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(50), default="controller")  # controller | station_master
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def get_id(self):
        return f"admin_{self.id}"


# ── Station ─────────────────────────────────────────────────────────────────
class Station(db.Model):
    __tablename__ = "stations"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    zone = db.Column(db.String(10), nullable=False)
    state = db.Column(db.String(60), default="", index=True)


# ── Train ───────────────────────────────────────────────────────────────────
class Train(db.Model):
    __tablename__ = "trains"
    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(10), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    train_type = db.Column(db.String(30), default="Superfast")
    runs_on = db.Column(db.String(40), default="Daily")
    is_active = db.Column(db.Boolean, default=True)

    stops = db.relationship("TrainStop", backref="train", lazy=True, order_by="TrainStop.stop_order")
    classes = db.relationship("TrainClass", backref="train", lazy=True)


# ── Train Route Stops ───────────────────────────────────────────────────────
class TrainStop(db.Model):
    __tablename__ = "train_stops"
    __table_args__ = (
        db.Index("ix_trainstop_route", "train_id", "station_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    train_id = db.Column(db.Integer, db.ForeignKey("trains.id"), nullable=False)
    station_id = db.Column(db.Integer, db.ForeignKey("stations.id"), nullable=False)
    stop_order = db.Column(db.Integer, nullable=False)
    arrival_time = db.Column(db.String(10))
    departure_time = db.Column(db.String(10))
    day = db.Column(db.Integer, default=1)
    distance_from_source = db.Column(db.Integer, default=0)

    station = db.relationship("Station")


# ── Class-wise Configuration per Train ──────────────────────────────────────
class TrainClass(db.Model):
    __tablename__ = "train_classes"
    __table_args__ = (
        db.UniqueConstraint("train_id", "class_type", name="uq_train_class"),
    )
    id = db.Column(db.Integer, primary_key=True)
    train_id = db.Column(db.Integer, db.ForeignKey("trains.id"), nullable=False)
    class_type = db.Column(db.String(5), nullable=False)  # SL, 3A, 2A, 1A
    total_seats = db.Column(db.Integer, nullable=False)
    available_seats = db.Column(db.Integer, nullable=False)
    fare_per_km = db.Column(db.Float, nullable=False)
    base_fare = db.Column(db.Float, default=0)


# ── Booking ─────────────────────────────────────────────────────────────────
class Booking(db.Model):
    __tablename__ = "bookings"
    __table_args__ = (
        db.Index("ix_booking_inventory", "train_id", "travel_date", "class_type", "booking_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    pnr = db.Column(db.String(10), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    train_id = db.Column(db.Integer, db.ForeignKey("trains.id"), nullable=False)
    from_station_id = db.Column(db.Integer, db.ForeignKey("stations.id"), nullable=False)
    to_station_id = db.Column(db.Integer, db.ForeignKey("stations.id"), nullable=False)
    from_stop_order = db.Column(db.Integer, default=1)
    to_stop_order = db.Column(db.Integer, default=99)
    travel_date = db.Column(db.Date, nullable=False, index=True)
    class_type = db.Column(db.String(5), nullable=False)
    quota = db.Column(db.String(10), default="GN")  # GN | TQ | LD | SS
    total_fare = db.Column(db.Float, nullable=False)
    discount_amount = db.Column(db.Float, default=0)
    coupon_code = db.Column(db.String(20), default="")
    final_amount = db.Column(db.Float, nullable=False)
    refund_amount = db.Column(db.Float, default=0)
    clerkage_fee = db.Column(db.Float, default=0)
    payment_status = db.Column(db.String(20), default="PENDING")  # PENDING | PAID | REFUNDED
    booking_status = db.Column(db.String(20), default="CONFIRMED")  # CONFIRMED | RAC | WL | CANCELLED
    payment_method = db.Column(db.String(60), default="UPI QR")
    payment_txn_id = db.Column(db.String(40), default="")
    contact_email = db.Column(db.String(120), default="")
    contact_mobile = db.Column(db.String(15), default="")
    booked_at = db.Column(db.DateTime, default=datetime.utcnow)
    cancelled_at = db.Column(db.DateTime, nullable=True)

    train = db.relationship("Train")
    from_station = db.relationship("Station", foreign_keys=[from_station_id])
    to_station = db.relationship("Station", foreign_keys=[to_station_id])
    passengers = db.relationship("Passenger", backref="booking", lazy=True, cascade="all, delete-orphan")
    notifications = db.relationship("NotificationLog", backref="booking", lazy=True, cascade="all, delete-orphan")


# ── Individual Passenger per Booking ────────────────────────────────────────
class Passenger(db.Model):
    __tablename__ = "passengers"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(10), nullable=False)
    berth_preference = db.Column(db.String(20), default="No Preference")
    coach = db.Column(db.String(5))
    seat_number = db.Column(db.Integer)
    berth_type = db.Column(db.String(20))
    status = db.Column(db.String(15), default="CNF")  # CNF | RAC | WL | CAN
    rac_wl_number = db.Column(db.Integer, nullable=True)


# ── RailMadad Grievance ────────────────────────────────────────────────────
class Grievance(db.Model):
    __tablename__ = "grievances"
    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(15), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=True)
    category = db.Column(db.String(60), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), default="OPEN")  # OPEN | IN_PROGRESS | RESOLVED
    ai_priority = db.Column(db.String(20), default="NORMAL")  # CRITICAL | HIGH | NORMAL | LOW
    ai_sentiment = db.Column(db.String(25), default="NEUTRAL")
    ai_suggested_reply = db.Column(db.Text, default="")
    admin_reply = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    booking = db.relationship("Booking")


# ── Coupon & Per-User Usage ─────────────────────────────────────────────────
class Coupon(db.Model):
    __tablename__ = "coupons"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), unique=True, nullable=False)
    discount_percent = db.Column(db.Float, nullable=False)
    max_discount = db.Column(db.Float, default=500)
    is_active = db.Column(db.Boolean, default=True)
    max_uses = db.Column(db.Integer, default=100)
    per_user_limit = db.Column(db.Integer, default=2)
    used_count = db.Column(db.Integer, default=0)


class CouponUsage(db.Model):
    __tablename__ = "coupon_usages"
    __table_args__ = (
        db.Index("ix_coupon_user", "coupon_id", "user_id"),
    )
    id = db.Column(db.Integer, primary_key=True)
    coupon_id = db.Column(db.Integer, db.ForeignKey("coupons.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=False)
    used_at = db.Column(db.DateTime, default=datetime.utcnow)


# ── Automated Notification Log ──────────────────────────────────────────────
class NotificationLog(db.Model):
    __tablename__ = "notification_logs"
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey("bookings.id"), nullable=True)
    pnr = db.Column(db.String(10), nullable=False)
    notif_type = db.Column(db.String(30), default="BOOKING_CONFIRMATION")
    recipient_email = db.Column(db.String(120), nullable=False)
    recipient_mobile = db.Column(db.String(15), nullable=False)
    subject = db.Column(db.String(200), nullable=False)
    message_body = db.Column(db.Text, nullable=False)
    delivery_status = db.Column(db.String(40), default="DISPATCHED")
    sent_at = db.Column(db.DateTime, default=datetime.utcnow)


# ── Temporary Checkout Seat Hold (7-Min TTL Lock) ───────────────────────────
class SeatHold(db.Model):
    __tablename__ = "seat_holds"
    __table_args__ = (
        db.Index("ix_seathold_lookup", "train_id", "travel_date", "class_type", "expires_at"),
    )
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(32), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    train_id = db.Column(db.Integer, db.ForeignKey("trains.id"), nullable=False)
    travel_date = db.Column(db.Date, nullable=False)
    class_type = db.Column(db.String(5), nullable=False)
    from_stop_order = db.Column(db.Integer, default=1)
    to_stop_order = db.Column(db.Integer, default=99)
    num_seats = db.Column(db.Integer, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ── Train Chart Preparation Record ──────────────────────────────────────────
class TrainChart(db.Model):
    __tablename__ = "train_charts"
    __table_args__ = (
        db.UniqueConstraint("train_id", "travel_date", name="uq_train_chart_date"),
    )
    id = db.Column(db.Integer, primary_key=True)
    train_id = db.Column(db.Integer, db.ForeignKey("trains.id"), nullable=False)
    travel_date = db.Column(db.Date, nullable=False)
    prepared_by = db.Column(db.String(80), nullable=False)
    promoted_count = db.Column(db.Integer, default=0)
    rac_assigned_count = db.Column(db.Integer, default=0)
    wl_refunded_count = db.Column(db.Integer, default=0)
    prepared_at = db.Column(db.DateTime, default=datetime.utcnow)

    train = db.relationship("Train")


# ── Admin Operations Audit Trail ────────────────────────────────────────────
class AdminAuditLog(db.Model):
    __tablename__ = "admin_audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=True)
    admin_username = db.Column(db.String(80), nullable=False)
    action = db.Column(db.String(60), nullable=False)
    target = db.Column(db.String(120), nullable=False)
    details = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ── Saved Passenger Master List (Frequent Co-Travelers) ─────────────────────
class SavedPassenger(db.Model):
    __tablename__ = "saved_passengers"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(10), nullable=False)
    berth_preference = db.Column(db.String(20), default="No Preference")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    owner = db.relationship(
        "User",
        backref=db.backref("saved_passengers", lazy=True, cascade="all, delete-orphan"),
    )

