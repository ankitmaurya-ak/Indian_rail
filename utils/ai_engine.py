"""
RailEase AI & Predictive Operations Engine.

Provides:
1. AI RailMadad Urgency Classifier, Sentiment Analyzer & Auto-Draft Controller Reply
2. AI Waitlist / RAC Confirmation Probability Predictor (logistic scoring model)
3. Natural-Language Travel Query Parser ("Find AC train Delhi to Varanasi tomorrow")
4. Smart Multi-Hop Connecting Route Finder (when no direct train exists)
5. Admin Revenue & Demand Intelligence Insights
"""

import math
import re
from datetime import date, timedelta


# ── 1. AI RailMadad Grievance Triage & Auto-Reply ───────────────────────────

CRITICAL_TERMS = {
    "medical", "emergency", "heart", "chest", "bleeding", "unconscious", "doctor",
    "ambulance", "faint", "accident", "injury", "harass", "harassment", "stalking",
    "safety", "women", "rpf", "theft", "stolen", "robbery", "fire", "smoke", "weapon",
}
HIGH_TERMS = {
    "refund", "upi", "debited", "failed", "double", "money", "ac", "cooling",
    "water", "overflow", "dirty", "blocked", "toilet", "cockroach", "spoiled",
    "poison", "rude", "misbehaved",
}
FRUSTRATED_TERMS = {
    "worst", "terrible", "pathetic", "horrible", "urgent", "immediately",
    "disgusting", "unacceptable", "never", "angry", "cheat", "fraud",
}


def analyze_grievance(category: str, subject: str, description: str, pnr: str | None = None) -> dict:
    """
    Classify grievance priority, passenger sentiment, and generate an AI draft
    response for Railway Controllers.
    """
    text = f"{category} {subject} {description}".lower()
    tokens = set(re.findall(r"[a-z0-9]+", text))

    crit_hits = len(tokens & CRITICAL_TERMS)
    high_hits = len(tokens & HIGH_TERMS)
    frust_hits = len(tokens & FRUSTRATED_TERMS)

    if crit_hits > 0 or "139" in text or "182" in text or "medical" in text or "security" in text:
        priority = "CRITICAL"
    elif high_hits >= 2 or "refund" in text or "housekeeping" in text:
        priority = "HIGH"
    elif high_hits == 1 or len(description) > 80:
        priority = "NORMAL"
    else:
        priority = "LOW"

    if priority == "CRITICAL":
        sentiment = "URGENT_DISTRESSED"
    elif frust_hits > 0 or "!" in description:
        sentiment = "FRUSTRATED"
    else:
        sentiment = "NEUTRAL"

    pnr_note = f" regarding PNR {pnr}" if pnr else ""
    cat_lower = (category or "").lower()

    if "medical" in cat_lower or crit_hits > 0 and "medical" in text:
        reply = (
            f"URGENT ALERT dispatched{pnr_note}: Onboard Train Superintendent & Railway Medical Team "
            "at the upcoming junction have been alerted via Helpline 139 for immediate bedside assistance."
        )
    elif "security" in cat_lower or "women" in cat_lower:
        reply = (
            f"RPF Security Squad (Helpline 182) notified immediately{pnr_note}. "
            "Escort personnel are being routed to your coach for passenger safety verification."
        )
    elif "refund" in cat_lower or "upi" in text:
        reply = (
            f"UPI Payment Reconciliation initiated{pnr_note}. Any debited amount for unconfirmed seats "
            "is automatically refunded to your source UPI VPA within 3-5 working days."
        )
    elif "housekeeping" in cat_lower or "clean" in text:
        reply = (
            f"Onboard Housekeeping Service (OBHS) supervisor has been assigned{pnr_note} "
            "to sanitize the coach and replenish bedroll/water supplies immediately."
        )
    elif "food" in cat_lower or "pantry" in text:
        reply = (
            f"IRCTC Pantry Catering Inspector alerted{pnr_note}. Quality inspection and replacement "
            "service have been ordered for your coach."
        )
    else:
        reply = (
            f"Thank you for contacting RailMadad{pnr_note}. Your concern has been escalated to the "
            "Divisional Operations Control Room for swift resolution."
        )

    return {
        "priority": priority,
        "sentiment": sentiment,
        "suggested_reply": reply,
    }


# ── 2. AI Waitlist / RAC Confirmation Probability Predictor ─────────────────

def predict_wl_confirmation(
    status: str,
    queue_number: int,
    class_type: str,
    train_type: str,
    travel_date_val: date,
) -> dict:
    """
    Logistic regression-style probability estimator for RAC/WL tickets.
    """
    if status == "CNF":
        return {"probability": 100, "label": "Confirmed", "badge": "success"}

    days_left = max(0, (travel_date_val - date.today()).days)
    base_logit = 1.6 if status == "RAC" else 0.35

    # Queue decay
    logit = base_logit - (0.14 * max(1, queue_number))

    # Days until journey improves odds (more time for cancellations)
    logit += min(1.4, days_left * 0.08)

    # Larger inventory classes (SL, 3A) see higher churn/cancellations
    class_bonus = {"SL": 0.45, "3A": 0.35, "2A": 0.1, "1A": -0.25}.get(class_type, 0.0)
    logit += class_bonus

    if train_type in ("Rajdhani", "Shatabdi"):
        logit += 0.15

    prob = int(round(100 / (1 + math.exp(-logit))))
    prob = max(8, min(97, prob))

    if prob >= 75:
        return {"probability": prob, "label": "High Chance", "badge": "success"}
    elif prob >= 45:
        return {"probability": prob, "label": "Moderate Chance", "badge": "warning"}
    return {"probability": prob, "label": "Low Chance", "badge": "danger"}


# ── 3. Natural-Language Journey Query Parser ────────────────────────────────

CITY_ALIASES = {
    "delhi": "NDLS", "new delhi": "NDLS", "ndls": "NDLS",
    "kanpur": "CNB", "cnb": "CNB",
    "varanasi": "BSB", "banaras": "BSB", "kashi": "BSB", "bsb": "BSB",
    "howrah": "HWH", "kolkata": "HWH", "calcutta": "HWH", "hwh": "HWH",
    "mumbai": "MMCT", "bombay": "MMCT", "mmct": "MMCT",
    "gorakhpur": "GKP", "gkp": "GKP",
    "bengaluru": "SBC", "bangalore": "SBC", "sbc": "SBC",
    "chennai": "MAS", "madras": "MAS", "mas": "MAS",
    "jaipur": "JP", "jp": "JP",
    "lucknow": "LKO", "lko": "LKO",
    "patna": "PNBE", "pnbe": "PNBE",
    "ahmedabad": "ADI", "adi": "ADI",
    "pune": "PUNE",
    "hyderabad": "HYB", "hyb": "HYB",
    "agra": "AGC", "agc": "AGC",
    "amritsar": "ASR", "asr": "ASR",
    "ludhiana": "LDH", "ldh": "LDH",
    "jalandhar": "JUC", "juc": "JUC",
    "chandigarh": "CDG", "cdg": "CDG",
    "ambala": "UMB", "umb": "UMB",
    "patiala": "PTA", "pta": "PTA",
}

_STATION_STOPWORDS = {
    "ac", "sl", "1a", "2a", "3a", "to", "in", "on", "at", "by", "or", "is", "of",
    "go", "no", "all", "day", "for", "get", "how", "one", "per", "run", "see",
    "the", "way", "who", "why", "you", "from", "with", "find", "book", "train",
    "trains", "ticket", "tickets", "tomorrow", "today", "cheap", "cheapest",
    "fastest", "fast", "best", "next", "near", "time", "seat", "seats",
}


def parse_travel_query(query: str, stations_list: list) -> dict:
    """
    Parse natural language like:
    'Find AC train from Delhi to Varanasi tomorrow cheapest'
    """
    q = (query or "").strip().lower()
    today_dt = date.today()

    # Date detection
    target_date = today_dt
    if "day after" in q:
        target_date = today_dt + timedelta(days=2)
    elif "tomorrow" in q:
        target_date = today_dt + timedelta(days=1)

    # Class detection (word-boundary safe so 'ac'/'sl' don't match substrings like 'active'/'class')
    pref_class = "ALL"
    if re.search(r"\b(1a|first class|1st class)\b", q):
        pref_class = "1A"
    elif re.search(r"\b(2a|2 tier|two tier)\b", q):
        pref_class = "2A"
    elif re.search(r"\b(3a|3 tier|three tier|ac)\b", q):
        pref_class = "3A"
    elif re.search(r"\b(sl|sleeper|cheap|cheapest|budget)\b", q):
        pref_class = "SL"

    sort_by = "cheapest" if any(k in q for k in ("cheap", "lowest", "budget")) else "fastest" if "fast" in q else "default"

    # Extract stations in order of appearance in query string
    found_stations = []
    candidates = {}
    for stn in stations_list:
        s_name = stn.name.lower()
        s_code = stn.code.lower()
        if s_name not in _STATION_STOPWORDS and len(s_name) >= 3:
            candidates.setdefault(s_name, stn.code)
        if s_code not in _STATION_STOPWORDS and len(s_code) >= 2:
            candidates.setdefault(s_code, stn.code)
    # City aliases take precedence for major hubs (e.g. "delhi" -> "NDLS")
    candidates.update(CITY_ALIASES)

    matches = []
    for key in sorted(candidates.keys(), key=len, reverse=True):
        pattern = r"\b" + re.escape(key) + r"\b"
        for m in re.finditer(pattern, q):
            code = candidates[key]
            matches.append((m.start(), -len(key), code))

    matches.sort(key=lambda x: (x[0], x[1]))
    for _, _, code in matches:
        if code not in found_stations:
            found_stations.append(code)

    from_code = found_stations[0] if len(found_stations) >= 1 else ""
    to_code = found_stations[1] if len(found_stations) >= 2 else ""

    return {
        "from_code": from_code,
        "to_code": to_code,
        "travel_date": target_date.isoformat(),
        "class_type": pref_class,
        "sort_by": sort_by,
    }


# ── 4. Smart Multi-Hop Connecting Route Finder ──────────────────────────────

def find_connecting_routes(all_trains: list, from_stn_id: int, to_stn_id: int, limit: int = 3) -> list:
    """
    Find 1-transfer connecting journeys (Train A: Origin -> Hub, Train B: Hub -> Destination)
    when no direct train exists between two stations.
    """
    leg1_candidates = []
    leg2_candidates = []

    for tr in all_trains:
        stops = {s.station_id: s for s in tr.stops}
        if from_stn_id in stops:
            orig_stop = stops[from_stn_id]
            for s in tr.stops:
                if s.stop_order > orig_stop.stop_order:
                    leg1_candidates.append((tr, orig_stop, s))
        if to_stn_id in stops:
            dest_stop = stops[to_stn_id]
            for s in tr.stops:
                if s.stop_order < dest_stop.stop_order:
                    leg2_candidates.append((tr, s, dest_stop))

    routes = []
    seen_pairs = set()
    for tr1, orig_s, hub1 in leg1_candidates:
        for tr2, hub2, dest_s in leg2_candidates:
            if hub1.station_id == hub2.station_id and tr1.id != tr2.id:
                key = (tr1.id, hub1.station_id, tr2.id)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                dist = (hub1.distance_from_source - orig_s.distance_from_source) + (
                    dest_s.distance_from_source - hub2.distance_from_source
                )
                routes.append({
                    "train1": tr1,
                    "train2": tr2,
                    "hub_station": hub1.station,
                    "orig_dep": orig_s.departure_time or orig_s.arrival_time,
                    "hub_arr": hub1.arrival_time or hub1.departure_time,
                    "hub_dep": hub2.departure_time or hub2.arrival_time,
                    "dest_arr": dest_s.arrival_time or dest_s.departure_time,
                    "total_distance": max(20, dist),
                })

    routes.sort(key=lambda r: r["total_distance"])
    return routes[:limit]


# ── 5. Admin AI Demand & Operations Insights ────────────────────────────────

def generate_demand_insights(bookings: list, grievances: list, trains: list) -> list:
    """Produce live operational & revenue insights for the Admin Console."""
    insights = []

    crit_open = sum(1 for g in grievances if g.status != "RESOLVED" and getattr(g, "ai_priority", "") == "CRITICAL")
    if crit_open > 0:
        insights.append({
            "type": "danger",
            "title": f"{crit_open} Critical AI-Flagged Grievance(s)",
            "detail": "Immediate Controller / RPF / Medical Helpline 139 action recommended.",
        })

    if bookings:
        route_counts = {}
        class_counts = {}
        for b in bookings:
            if b.booking_status != "CANCELLED":
                route = f"{b.from_station.code} → {b.to_station.code}"
                route_counts[route] = route_counts.get(route, 0) + 1
                class_counts[b.class_type] = class_counts.get(b.class_type, 0) + 1

        if route_counts:
            top_route, cnt = max(route_counts.items(), key=lambda x: x[1])
            insights.append({
                "type": "primary",
                "title": f"Highest Demand Corridor: {top_route}",
                "detail": f"{cnt} active reservation(s). Consider deploying extra coach capacity on peak weekends.",
            })
        if class_counts:
            top_cls, c_cnt = max(class_counts.items(), key=lambda x: x[1])
            insights.append({
                "type": "warning",
                "title": f"Most Booked Class: {top_cls}",
                "detail": f"{c_cnt} bookings in {top_cls}. Dynamic pricing adjustment available in Fleet Console.",
            })
    else:
        insights.append({
            "type": "info",
            "title": "Demand Forecast Ready",
            "detail": f"Monitoring {len(trains)} active trains across 15 junctions for booking velocity.",
        })

    return insights
