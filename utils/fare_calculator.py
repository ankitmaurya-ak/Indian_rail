"""
Indian Railway fare calculation engine.

Base fare is computed from distance × per-km rate + base charge.
Supports train-specific TrainClass overrides (custom_base, custom_per_km)
and IRCTC Quotas (GN General, TQ Tatkal, LD Ladies, SS Senior Citizen).
Surcharges for Superfast, Rajdhani, etc. are applied.
GST: 5% on all classes.
"""

CLASS_RATES = {
    "SL": {"per_km": 0.60, "base": 130, "reservation": 20},
    "3A": {"per_km": 1.40, "base": 280, "reservation": 40},
    "2A": {"per_km": 2.10, "base": 450, "reservation": 50},
    "1A": {"per_km": 3.50, "base": 750, "reservation": 60},
}

SURCHARGES = {
    "Superfast": 75,
    "Rajdhani": 150,
    "Shatabdi": 125,
    "Express": 0,
}

# Authentic IRCTC Tatkal charge brackets (30% of base fare bounded by min/max)
TATKAL_BOUNDS = {
    "SL": {"min": 100.0, "max": 200.0},
    "3A": {"min": 300.0, "max": 400.0},
    "2A": {"min": 400.0, "max": 500.0},
    "1A": {"min": 400.0, "max": 500.0},
}

QUOTA_LABELS = {
    "GN": "General (GN)",
    "TQ": "Tatkal (TQ)",
    "LD": "Ladies (LD)",
    "SS": "Senior Citizen (SS)",
}

GST_RATE = 0.05  # 5%

# Cancellation clerkage fees (IRCTC standard)
CANCELLATION_FEES = {
    "SL": 120,
    "3A": 180,
    "2A": 200,
    "1A": 240,
}


def calculate_fare(
    distance_km: int,
    class_type: str,
    train_type: str = "Superfast",
    custom_base: float | None = None,
    custom_per_km: float | None = None,
    quota: str = "GN",
) -> dict:
    """
    Calculate the total fare for a given distance, class, train type, and quota.
    """
    rates = CLASS_RATES.get(class_type, CLASS_RATES["SL"])
    surcharge = SURCHARGES.get(train_type, 0)

    base_charge = custom_base if custom_base is not None and custom_base > 0 else rates["base"]
    per_km_rate = custom_per_km if custom_per_km is not None and custom_per_km > 0 else rates["per_km"]

    base = base_charge + (max(0, distance_km) * per_km_rate)
    reservation = rates["reservation"]

    tatkal_charge = 0.0
    if quota == "TQ":
        bounds = TATKAL_BOUNDS.get(class_type, TATKAL_BOUNDS["SL"])
        tatkal_charge = round(min(bounds["max"], max(bounds["min"], base * 0.30)), 2)

    subtotal = base + surcharge + reservation + tatkal_charge
    gst = round(subtotal * GST_RATE, 2)
    total = round(subtotal + gst, 2)

    return {
        "base_fare": round(base, 2),
        "surcharge": surcharge,
        "reservation_charge": reservation,
        "tatkal_charge": tatkal_charge,
        "gst": gst,
        "total": total,
    }


def calculate_refund(fare: float, class_type: str, booking_status: str = "CONFIRMED", quota: str = "GN") -> dict:
    """
    Calculate refund after IRCTC-standard clerkage fee deduction.
    Note: Confirmed Tatkal tickets deduct 100% (or strict fee), while WL/RAC/Chart-cancelled WL get lower/zero clerkage.
    """
    if booking_status in ("RAC", "WL"):
        clerkage = 60.0  # IRCTC standard WL/RAC clerkage
    elif quota == "TQ" and booking_status == "CONFIRMED":
        # Confirmed Tatkal cancellation: 50% retention demo rule or strict non-refundable notice
        clerkage = round(fare * 0.50, 2)
    else:
        clerkage = float(CANCELLATION_FEES.get(class_type, 120))

    applied_clerkage = min(fare, clerkage)
    refund = max(0.0, fare - applied_clerkage)
    return {
        "original_fare": round(fare, 2),
        "clerkage_fee": round(applied_clerkage, 2),
        "refund_amount": round(refund, 2),
    }
