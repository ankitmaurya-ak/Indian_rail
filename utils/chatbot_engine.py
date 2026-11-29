"""
RailEase Multi-Turn AI Concierge Engine (Local Grounded Router + Optional Gemini LLM).

Supports multi-turn context across:
- Live & local train search / fares / seat availability / connecting routes
- Local & live RapidAPI 10-digit PNR status tracking
- RailMadad grievance lookup (RM-xxxxx)
- Active promo coupons, IRCTC quotas (GN/TQ/LD/SS), cancellation clerkage & chart rules
- Optional Google Gemini enhancement via GEMINI_API_KEY in .env (with instant local fallback)
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from flask import url_for

from models import Station, Train, Booking, Grievance, Coupon
from routes.helpers import (
    parse_travel_date,
    train_runs_on_date,
    get_availability_summary,
    calc_duration,
)
from utils.ai_engine import parse_travel_query, find_connecting_routes
from utils.fare_calculator import calculate_fare
from utils.live_rail_api import fetch_live_pnr_status


DEFAULT_SUGGESTIONS = [
    "AC train Delhi to Varanasi tomorrow",
    "What are Tatkal & Senior quotas?",
    "Cancellation & clerkage refund rules",
    "Active promo coupons",
]


def _extract_last_route_context(history: list) -> dict:
    for turn in reversed(history or []):
        ctx = turn.get("context") if isinstance(turn, dict) else None
        if isinstance(ctx, dict) and ctx.get("from_code") and ctx.get("to_code"):
            return ctx
    return {}


def _detect_quota(text_lower: str) -> str:
    if re.search(r"\b(tatkal|tq)\b", text_lower):
        return "TQ"
    if re.search(r"\b(ladies|women|ld)\b", text_lower):
        return "LD"
    if re.search(r"\b(senior|elderly|ss)\b", text_lower):
        return "SS"
    return "GN"


def _call_gemini(
    api_key: str,
    model: str,
    user_message: str,
    history: list,
    grounded_facts: str,
) -> str | None:
    if not api_key:
        return None
    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{urllib.parse.quote(model)}:generateContent"
    )
    sys_prompt = (
        "You are RailEase AI Concierge, the helpful Indian Railways booking assistant inside the RailEase web app. "
        "Keep answers concise (2-5 short sentences or crisp bullets), friendly, and strictly grounded in the facts below. "
        "Never invent fake train numbers, fares, or PNR statuses not present in Grounded Facts.\n\n"
        f"Grounded RailEase Facts:\n{grounded_facts}"
    )

    contents = []
    for turn in (history or [])[-6:]:
        role = "model" if turn.get("role") == "bot" else "user"
        txt = (turn.get("text") or "").strip()
        if txt:
            contents.append({"role": role, "parts": [{"text": txt[:500]}]})
    contents.append({"role": "user", "parts": [{"text": user_message[:600]}]})

    body = json.dumps({
        "system_instruction": {"parts": [{"text": sys_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 320},
    }).encode("utf-8")

    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cands = data.get("candidates") or []
        if not cands:
            return None
        parts = (cands[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except Exception:
        return None


def ask_railease_chatbot(message: str, history: list, app_cfg: dict) -> dict:
    """
    Process a conversational user turn and return a rich structured payload:
    {reply, cards, search_url, suggestions, source, context}.
    """
    raw = (message or "").strip()
    q = raw.lower()
    cards = []
    links = []
    context = {}
    suggestions = list(DEFAULT_SUGGESTIONS)
    grounded_facts = []
    local_reply = ""

    # 1. Check 10-Digit PNR Lookup inside Chat
    pnr_match = re.search(r"\b(\d{10})\b", raw)
    if pnr_match:
        pnr_val = pnr_match.group(1)
        bk = Booking.query.filter_by(pnr=pnr_val).first()
        if bk:
            pax_summary = ", ".join(
                f"{p.name} ({p.status} {p.coach}/{p.seat_number})" for p in bk.passengers
            )
            local_reply = (
                f"PNR {bk.pnr} ({bk.train.number} {bk.train.name}): {bk.from_station.code} → {bk.to_station.code} "
                f"on {bk.travel_date.isoformat()} [{bk.class_type}/{bk.quota or 'GN'}] is {bk.booking_status}. "
                f"Passengers: {pax_summary}."
            )
            cards.append({
                "kind": "pnr",
                "pnr": bk.pnr,
                "train": f"{bk.train.number} {bk.train.name}",
                "route": f"{bk.from_station.code} → {bk.to_station.code}",
                "date": bk.travel_date.isoformat(),
                "status": bk.booking_status,
                "detail": pax_summary,
            })
            links.append({"label": "Open Full PNR Timeline", "url": url_for("booking.pnr_enquiry", pnr=bk.pnr)})
            grounded_facts.append(local_reply)
            suggestions = ["Cancellation & clerkage rules", "File RailMadad complaint", "Search another train"]
        elif app_cfg.get("RAPIDAPI_KEY"):
            live_res = fetch_live_pnr_status(
                pnr_val,
                app_cfg["RAPIDAPI_KEY"],
                api_host=app_cfg.get("RAPIDAPI_HOST", "irctc-indian-railway-pnr-status.p.rapidapi.com"),
                pnr_path=app_cfg.get("RAPIDAPI_PNR_PATH", "/getPNRStatus"),
                timeout=float(app_cfg.get("RAPIDAPI_TIMEOUT", 5)),
            )
            if live_res["ok"] and live_res["pnr_data"]:
                pd = live_res["pnr_data"]
                local_reply = (
                    f"Live IRCTC PNR {pd['pnr']} ({pd['train_number']} {pd['train_name']}): "
                    f"{pd['from_station']} → {pd['to_station']} on {pd['journey_date']} [{pd['class_type']}] "
                    f"— Chart: {pd['chart_status']}."
                )
                cards.append({
                    "kind": "pnr",
                    "pnr": pd["pnr"],
                    "train": f"{pd['train_number']} {pd['train_name']}",
                    "route": f"{pd['from_station']} → {pd['to_station']}",
                    "date": pd["journey_date"],
                    "status": pd["chart_status"],
                    "detail": f"{len(pd['passengers'])} passenger(s)",
                })
                links.append({"label": "View Full PNR Details", "url": url_for("booking.pnr_enquiry", pnr=pd["pnr"])})
                grounded_facts.append(local_reply)
            else:
                local_reply = f"I couldn't find PNR {pnr_val} in RailEase bookings ({live_res['error']})."
                grounded_facts.append(local_reply)
        else:
            local_reply = (
                f"No RailEase booking matched PNR {pnr_val}. "
                "You can double-check the 10-digit PNR or look up your tickets under My Bookings."
            )
            links.append({"label": "Go to PNR Status Page", "url": url_for("booking.pnr_enquiry")})
            grounded_facts.append(local_reply)

    # 2. Check RailMadad Complaint Reference (RM-xxxxx)
    elif re.search(r"\b(RM-[A-Z0-9]+)\b", raw, re.I):
        ref_code = re.search(r"\b(RM-[A-Z0-9]+)\b", raw, re.I).group(1).upper()
        gr = Grievance.query.filter(Grievance.reference_code.ilike(ref_code)).first()
        if gr:
            local_reply = (
                f"RailMadad Ticket {gr.reference_code} ({gr.category}): Status is {gr.status} "
                f"[AI Priority: {gr.ai_priority}]. "
                + (f"Controller Reply: {gr.admin_reply}" if gr.admin_reply else "Queued for Controller review.")
            )
            links.append({"label": "Open RailMadad Tracker", "url": url_for("grievance.grievance_portal", ref=gr.reference_code)})
        else:
            local_reply = f"No complaint found with reference code {ref_code}. Verify the ID on the RailMadad page."
            links.append({"label": "Open RailMadad", "url": url_for("grievance.grievance_portal")})
        grounded_facts.append(local_reply)

    # 3. Route / Train Search (with multi-turn context memory!)
    if not local_reply:
        stations = Station.query.all()
        parsed = parse_travel_query(raw, stations)
        from_code = parsed["from_code"]
        to_code = parsed["to_code"]
        travel_date_str = parsed["travel_date"]
        class_type = parsed["class_type"]

        # Carry over origin/destination from prior chat turn ONLY for route-refinement follow-ups (not FAQs!)
        is_faq_topic = bool(re.search(
            r"\b(cancel\w*|refund\w*|clerkage|coupon\w*|promo\w*|discount\w*|offer\w*|hold|timer|upi|chart\w*|rac|waitlist|wl|quota\w*|help|hello|hi)\b",
            q,
        ))
        is_route_followup = bool(re.search(
            r"\b(1a|2a|3a|sl|sleeper|ac|cheap\w*|lowest|budget|fast\w*|tomorrow|day after|today|tatkal|ladies|senior|trains?|fares?|price|seats?|connect\w*)\b",
            q,
        ))
        if (not from_code or not to_code) and not is_faq_topic and is_route_followup:
            prev_ctx = _extract_last_route_context(history)
            if prev_ctx:
                from_code = from_code or prev_ctx.get("from_code", "")
                to_code = to_code or prev_ctx.get("to_code", "")
                if not re.search(r"\b(today|tomorrow|day after)\b", q) and prev_ctx.get("travel_date"):
                    travel_date_str = prev_ctx["travel_date"]
                if class_type == "ALL" and prev_ctx.get("class_type"):
                    class_type = prev_ctx["class_type"]

        if from_code and to_code and from_code != to_code:
            quota = _detect_quota(q)
            travel_date_val = parse_travel_date(travel_date_str)
            from_stn = Station.query.filter_by(code=from_code).first()
            to_stn = Station.query.filter_by(code=to_code).first()

            if from_stn and to_stn and travel_date_val:
                context = {
                    "from_code": from_code,
                    "to_code": to_code,
                    "travel_date": travel_date_str,
                    "class_type": class_type,
                    "quota": quota,
                }
                all_trains = Train.query.filter_by(is_active=True).all()
                running = [tr for tr in all_trains if train_runs_on_date(tr.runs_on, travel_date_val)]
                found_trains = []

                for tr in running:
                    stops = {s.station_id: s for s in tr.stops}
                    if from_stn.id in stops and to_stn.id in stops:
                        f_s = stops[from_stn.id]
                        t_s = stops[to_stn.id]
                        if f_s.stop_order < t_s.stop_order:
                            dist = max(10, t_s.distance_from_source - f_s.distance_from_source)
                            dep = f_s.departure_time or f_s.arrival_time
                            arr = t_s.arrival_time or t_s.departure_time
                            dur = calc_duration(dep, arr, f_s.day, t_s.day)
                            cls_candidates = [
                                c for c in tr.classes
                                if class_type == "ALL" or c.class_type == class_type
                            ] or tr.classes
                            best_tc = min(cls_candidates, key=lambda c: c.fare_per_km)
                            fare_info = calculate_fare(
                                dist, best_tc.class_type, tr.train_type,
                                custom_base=best_tc.base_fare, custom_per_km=best_tc.fare_per_km, quota=quota,
                            )
                            avail = get_availability_summary(
                                best_tc, travel_date_val, tr.train_type, f_s.stop_order, t_s.stop_order
                            )
                            found_trains.append({
                                "kind": "train",
                                "number": tr.number,
                                "name": tr.name,
                                "dep": dep,
                                "arr": arr,
                                "duration": dur,
                                "class_type": best_tc.class_type,
                                "fare": fare_info["total"],
                                "availability": avail["label"],
                            })

                if parsed["sort_by"] == "cheapest":
                    found_trains.sort(key=lambda r: r["fare"])

                search_url = url_for(
                    "booking.search_trains",
                    from_station=from_code,
                    to_station=to_code,
                    travel_date=travel_date_str,
                    class_type=class_type,
                    quota=quota,
                )
                links.append({"label": f"Book {from_code} → {to_code} Trains", "url": search_url})

                if found_trains:
                    cards.extend(found_trains[:4])
                    train_lines = "; ".join(
                        f"{t['number']} {t['name']} ({t['dep']}→{t['arr']}, {t['class_type']} ₹{t['fare']}, {t['availability']})"
                        for t in found_trains[:4]
                    )
                    local_reply = (
                        f"Found {len(found_trains)} direct train(s) from {from_stn.name} ({from_code}) to "
                        f"{to_stn.name} ({to_code}) on {travel_date_str} [{quota} quota]: {train_lines}."
                    )
                    suggestions = [
                        f"Show cheapest Sleeper {from_code} to {to_code}",
                        f"Try Tatkal quota {from_code} to {to_code}",
                        "What are the active promo coupons?",
                    ]
                else:
                    conns = find_connecting_routes(running, from_stn.id, to_stn.id)
                    if conns:
                        for c in conns:
                            cards.append({
                                "kind": "connecting",
                                "hub": f"{c['hub_station'].name} ({c['hub_station'].code})",
                                "train1": f"{c['train1'].number} {c['train1'].name}",
                                "train2": f"{c['train2'].number} {c['train2'].name}",
                                "dep": c["orig_dep"],
                                "arr": c["dest_arr"],
                            })
                        local_reply = (
                            f"No direct train operates {from_code} → {to_code} on {travel_date_str}, "
                            f"but I found {len(conns)} 1-stop connecting route(s) (via {conns[0]['hub_station'].code})."
                        )
                    else:
                        local_reply = f"No trains operate from {from_code} to {to_code} on {travel_date_str}."
                grounded_facts.append(local_reply)

    # 4. IRCTC Rules, Refunds, Quotas, Seat Holds, Coupons, & Help FAQs
    if not local_reply:
        if any(k in q for k in ("cancel", "refund", "clerkage", "deduct", "fee")):
            local_reply = (
                "IRCTC cancellation clerkage per confirmed passenger: SL ₹120, 3A ₹180, 2A ₹200, 1A ₹240. "
                "When a Confirmed ticket is cancelled, earliest RAC/WL passengers promote automatically. "
                "Unconfirmed Waitlist (WL) PNRs after Final Chart Preparation receive a 100% full refund with ₹0 clerkage."
            )
            grounded_facts.append(local_reply)
            links.append({"label": "View My Bookings", "url": url_for("booking.my_bookings")})
        elif any(k in q for k in ("quota", "tatkal", "ladies", "senior", "tq", "ld", "ss")):
            local_reply = (
                "RailEase supports 4 IRCTC quotas: General (GN), Tatkal (TQ — regulated surcharge, promo coupons disabled), "
                "Ladies (LD — restricted to Female passengers & children under 12), and Senior Citizen (SS — requires >=1 passenger aged 60+ or 58+ Female, auto-prioritizes Lower berths)."
            )
            grounded_facts.append(local_reply)
            links.append({"label": "Search With Quotas", "url": url_for("booking.search_trains")})
        elif any(k in q for k in ("coupon", "promo", "discount", "offer", "code")):
            active_coupons = Coupon.query.filter_by(is_active=True).all()
            if active_coupons:
                c_txt = ", ".join(
                    f"{c.code} ({int(c.discount_percent)}% off up to ₹{int(c.max_discount)}, limit {c.per_user_limit}/user)"
                    for c in active_coupons
                )
                local_reply = f"Active RailEase coupons (applicable on non-Tatkal quotas): {c_txt}."
            else:
                local_reply = "No active promo coupons right now."
            grounded_facts.append(local_reply)
        elif any(k in q for k in ("hold", "timer", "7 min", "upi", "pay", "lock")):
            local_reply = (
                "When you continue to UPI checkout, RailEase temporarily holds your selected seats for 7 minutes "
                "using a live countdown timer so no one else can double-book them. Pay via Dynamic UPI QR or Direct VPA, "
                "or click 'Cancel Checkout & Release Held Seats' anytime."
            )
            grounded_facts.append(local_reply)
        elif any(k in q for k in ("chart", "rac", "waitlist", "wl")):
            local_reply = (
                "Before charting, RAC/WL tickets show AI confirmation odds and auto-promote if seats free up. "
                "When Controllers finalize the chart at /admin/charts, remaining RAC passengers receive shared Side Lower berths "
                "and unconfirmed WL tickets auto-refund 100%."
            )
            grounded_facts.append(local_reply)
        elif any(k in q for k in ("hi", "hello", "hey", "help", "namaste", "start")):
            local_reply = (
                "Namaste! I'm RailEase AI Concierge. I can find direct or 1-stop connecting trains, check live or local 10-digit PNRs, "
                "track RailMadad complaints (RM-xxxxx), explain Quotas & Cancellation fees, or share active discount coupons."
            )
            grounded_facts.append(local_reply)
        else:
            local_reply = (
                "Ask me things like: 'AC train from Delhi to Varanasi tomorrow', 'Check PNR 4212345678', "
                "'Tatkal vs Senior quota rules', 'Cancellation charges', or 'Active promo coupons'."
            )
            grounded_facts.append(local_reply)

    source = "local"
    gemini_text = _call_gemini(
        app_cfg.get("GEMINI_API_KEY", ""),
        app_cfg.get("GEMINI_MODEL", "gemini-2.5-flash"),
        raw,
        history,
        "\n".join(grounded_facts),
    )
    final_reply = gemini_text if gemini_text else local_reply
    if gemini_text:
        source = "gemini"

    return {
        "reply": final_reply,
        "cards": cards,
        "links": links,
        "suggestions": suggestions[:4],
        "source": source,
        "context": context,
    }
