"""
seed_data.py — Populate the database with Indian Railway stations, bidirectional trains,
routes, admin accounts, and promo coupons. Safe & idempotent to re-run.
"""

from app import app
from models import db, Station, Train, TrainStop, TrainClass, Admin, Coupon
from utils.allocation import CLASS_CONFIG
from utils.fare_calculator import CLASS_RATES


def seed():
    with app.app_context():
        db.create_all()

        # ── Stations ────────────────────────────────────────────────────────
        stations = [
            ("NDLS", "New Delhi", "NR"),
            ("CNB", "Kanpur Central", "NCR"),
            ("BSB", "Varanasi Junction", "NER"),
            ("HWH", "Howrah Junction", "ER"),
            ("MMCT", "Mumbai Central", "WR"),
            ("GKP", "Gorakhpur Junction", "NER"),
            ("SBC", "KSR Bengaluru", "SWR"),
            ("MAS", "Chennai Central", "SR"),
            ("JP", "Jaipur Junction", "NWR"),
            ("LKO", "Lucknow Charbagh", "NR"),
            ("PNBE", "Patna Junction", "ECR"),
            ("ADI", "Ahmedabad Junction", "WR"),
            ("PUNE", "Pune Junction", "CR"),
            ("HYB", "Hyderabad Deccan", "SCR"),
            ("AGC", "Agra Cantt", "NCR"),
        ]
        added_stn = 0
        for code, name, zone in stations:
            if not Station.query.filter_by(code=code).first():
                db.session.add(Station(code=code, name=name, zone=zone))
                added_stn += 1
        db.session.commit()
        if added_stn:
            print(f"✅ Seeded {added_stn} stations.")

        stn = {s.code: s for s in Station.query.all()}

        # ── Bidirectional Express / Rajdhani / Shatabdi Trains ──────────────
        trains_data = [
            {
                "number": "12301",
                "name": "Howrah Rajdhani Express",
                "train_type": "Rajdhani",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "16:55", 1, 0),
                    ("CNB", 2, "21:38", "21:43", 1, 440),
                    ("BSB", 3, "01:40", "01:50", 2, 764),
                    ("PNBE", 4, "06:00", "06:10", 2, 995),
                    ("HWH", 5, "09:55", None, 2, 1447),
                ],
                "classes": ["3A", "2A", "1A"],
            },
            {
                "number": "12302",
                "name": "New Delhi Rajdhani Express",
                "train_type": "Rajdhani",
                "runs_on": "Daily",
                "stops": [
                    ("HWH", 1, None, "16:50", 1, 0),
                    ("PNBE", 2, "20:25", "20:35", 1, 452),
                    ("BSB", 3, "23:45", "23:55", 1, 683),
                    ("CNB", 4, "04:05", "04:10", 2, 1007),
                    ("NDLS", 5, "10:05", None, 2, 1447),
                ],
                "classes": ["3A", "2A", "1A"],
            },
            {
                "number": "12002",
                "name": "New Delhi Shatabdi Express",
                "train_type": "Shatabdi",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "06:10", 1, 0),
                    ("AGC", 2, "08:08", "08:13", 1, 195),
                    ("CNB", 3, "10:25", "10:30", 1, 440),
                    ("LKO", 4, "12:40", None, 1, 511),
                ],
                "classes": ["3A", "2A"],
            },
            {
                "number": "12001",
                "name": "Lucknow Shatabdi Express",
                "train_type": "Shatabdi",
                "runs_on": "Daily",
                "stops": [
                    ("LKO", 1, None, "15:35", 1, 0),
                    ("CNB", 2, "16:50", "16:55", 1, 71),
                    ("AGC", 3, "19:55", "20:00", 1, 316),
                    ("NDLS", 4, "22:15", None, 1, 511),
                ],
                "classes": ["3A", "2A"],
            },
            {
                "number": "12555",
                "name": "Gorakhdham Superfast Express",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "14:30", 1, 0),
                    ("LKO", 2, "20:30", "20:40", 1, 511),
                    ("BSB", 3, "01:15", "01:25", 2, 764),
                    ("GKP", 4, "05:45", None, 2, 1030),
                ],
                "classes": ["SL", "3A", "2A"],
            },
            {
                "number": "12556",
                "name": "Gorakhdham Return Superfast",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("GKP", 1, None, "16:35", 1, 0),
                    ("BSB", 2, "20:40", "20:50", 1, 266),
                    ("LKO", 3, "01:20", "01:30", 2, 519),
                    ("NDLS", 4, "09:45", None, 2, 1030),
                ],
                "classes": ["SL", "3A", "2A"],
            },
            {
                "number": "12952",
                "name": "Mumbai Rajdhani Express",
                "train_type": "Rajdhani",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "16:35", 1, 0),
                    ("JP", 2, "22:30", "22:35", 1, 308),
                    ("ADI", 3, "04:00", "04:10", 2, 935),
                    ("MMCT", 4, "08:35", None, 2, 1384),
                ],
                "classes": ["3A", "2A", "1A"],
            },
            {
                "number": "12951",
                "name": "Mumbai Central Rajdhani",
                "train_type": "Rajdhani",
                "runs_on": "Daily",
                "stops": [
                    ("MMCT", 1, None, "17:00", 1, 0),
                    ("ADI", 2, "22:15", "22:25", 1, 449),
                    ("JP", 3, "04:10", "04:15", 2, 1076),
                    ("NDLS", 4, "08:32", None, 2, 1384),
                ],
                "classes": ["3A", "2A", "1A"],
            },
            {
                "number": "12627",
                "name": "Karnataka Express",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "21:15", 1, 0),
                    ("AGC", 2, "23:45", "23:50", 1, 195),
                    ("PUNE", 3, "16:15", "16:25", 2, 1177),
                    ("SBC", 4, "06:20", None, 3, 2444),
                ],
                "classes": ["SL", "3A", "2A", "1A"],
            },
            {
                "number": "12628",
                "name": "Karnataka Return Express",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("SBC", 1, None, "19:20", 1, 0),
                    ("PUNE", 2, "10:15", "10:25", 2, 1267),
                    ("AGC", 3, "05:30", "05:35", 3, 2249),
                    ("NDLS", 4, "09:00", None, 3, 2444),
                ],
                "classes": ["SL", "3A", "2A", "1A"],
            },
            {
                "number": "12839",
                "name": "Howrah Chennai Mail",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("HWH", 1, None, "23:00", 1, 0),
                    ("BSB", 2, "07:30", "07:40", 2, 678),
                    ("HYB", 3, "21:00", "21:15", 2, 1495),
                    ("MAS", 4, "05:00", None, 3, 1660),
                ],
                "classes": ["SL", "3A", "2A"],
            },
            {
                "number": "12840",
                "name": "Chennai Howrah Mail",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("MAS", 1, None, "19:15", 1, 0),
                    ("HYB", 2, "06:10", "06:25", 2, 165),
                    ("BSB", 3, "20:00", "20:10", 2, 982),
                    ("HWH", 4, "04:50", None, 3, 1660),
                ],
                "classes": ["SL", "3A", "2A"],
            },
            {
                "number": "12559",
                "name": "Shiv Ganga Express",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "18:55", 1, 0),
                    ("CNB", 2, "23:40", "23:50", 1, 440),
                    ("BSB", 3, "04:40", None, 2, 764),
                ],
                "classes": ["SL", "3A", "2A", "1A"],
            },
            {
                "number": "12560",
                "name": "Shiv Ganga Return Express",
                "train_type": "Superfast",
                "runs_on": "Daily",
                "stops": [
                    ("BSB", 1, None, "22:15", 1, 0),
                    ("CNB", 2, "03:00", "03:10", 2, 324),
                    ("NDLS", 3, "08:25", None, 2, 764),
                ],
                "classes": ["SL", "3A", "2A", "1A"],
            },
            {
                "number": "12309",
                "name": "Rajendra Nagar Patna Rajdhani",
                "train_type": "Rajdhani",
                "runs_on": "Daily",
                "stops": [
                    ("NDLS", 1, None, "17:20", 1, 0),
                    ("CNB", 2, "22:05", "22:10", 1, 440),
                    ("BSB", 3, "02:15", "02:25", 2, 764),
                    ("PNBE", 4, "07:40", None, 2, 995),
                ],
                "classes": ["3A", "2A", "1A"],
            },
            {
                "number": "12310",
                "name": "Patna New Delhi Rajdhani",
                "train_type": "Rajdhani",
                "runs_on": "Daily",
                "stops": [
                    ("PNBE", 1, None, "19:10", 1, 0),
                    ("BSB", 2, "22:20", "22:30", 1, 231),
                    ("CNB", 3, "02:35", "02:40", 2, 555),
                    ("NDLS", 4, "07:40", None, 2, 995),
                ],
                "classes": ["3A", "2A", "1A"],
            },
        ]

        added_trains = 0
        for td in trains_data:
            if Train.query.filter_by(number=td["number"]).first():
                continue
            train = Train(
                number=td["number"],
                name=td["name"],
                train_type=td["train_type"],
                runs_on=td["runs_on"],
                is_active=True,
            )
            db.session.add(train)
            db.session.flush()

            for code, order, arr, dep, day, dist in td["stops"]:
                db.session.add(TrainStop(
                    train_id=train.id,
                    station_id=stn[code].id,
                    stop_order=order,
                    arrival_time=arr,
                    departure_time=dep,
                    day=day,
                    distance_from_source=dist,
                ))

            for cls in td["classes"]:
                cfg = CLASS_CONFIG[cls]
                total = cfg["num_coaches"] * cfg["berths_per_coach"]
                rates = CLASS_RATES[cls]
                db.session.add(TrainClass(
                    train_id=train.id,
                    class_type=cls,
                    total_seats=total,
                    available_seats=total,
                    fare_per_km=rates["per_km"],
                    base_fare=rates["base"],
                ))
            added_trains += 1

        db.session.commit()
        if added_trains:
            print(f"✅ Seeded {added_trains} trains with routes and classes.")

        # ── Default Admins ──────────────────────────────────────────────────
        if not Admin.query.filter_by(username="admin").first():
            admin = Admin(username="admin", full_name="Railway Controller", role="controller")
            admin.set_password("admin123")
            db.session.add(admin)

        if not Admin.query.filter_by(username="stationmaster").first():
            master = Admin(username="stationmaster", full_name="Station Master", role="station_master")
            master.set_password("master123")
            db.session.add(master)

        db.session.commit()

        # ── Coupons ─────────────────────────────────────────────────────────
        coupons = [
            ("RAIL10", 10, 500, 100, 5),
            ("FESTIVE20", 20, 1000, 50, 3),
            ("FIRST50", 50, 300, 10, 1),
            ("WELCOME5", 5, 200, 500, 2),
        ]
        for code, pct, max_disc, max_uses, per_user in coupons:
            if not Coupon.query.filter_by(code=code).first():
                db.session.add(Coupon(
                    code=code,
                    discount_percent=pct,
                    max_discount=max_disc,
                    is_active=True,
                    max_uses=max_uses,
                    per_user_limit=per_user,
                    used_count=0,
                ))
        db.session.commit()

        print("🚂 RailEase database seeding complete!")


if __name__ == "__main__":
    seed()
