from flask import Blueprint, request, jsonify, url_for, session, current_app
from sqlalchemy import or_, case

from extensions import limiter
from models import Station, Train
from routes.helpers import parse_travel_date, train_runs_on_date, get_availability_summary, calc_duration
from utils.ai_engine import parse_travel_query, find_connecting_routes
from utils.chatbot_engine import ask_railease_chatbot, DEFAULT_SUGGESTIONS
from utils.fare_calculator import calculate_fare

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/ai-assistant", methods=["POST"])
def ai_assistant():
    payload = request.get_json(silent=True) or {}
    query = payload.get("query", "").strip()
    if not query:
        return jsonify({"error": "Please describe your journey (e.g. 'AC train Delhi to Varanasi tomorrow')."}), 400

    stations = Station.query.all()
    parsed = parse_travel_query(query, stations)
    from_code = parsed["from_code"]
    to_code = parsed["to_code"]
    travel_date_str = parsed["travel_date"]
    travel_date_val = parse_travel_date(travel_date_str)

    if not from_code or not to_code:
        return jsonify({
            "reply": "I couldn't detect both origin and destination cities. Try e.g. 'AC train from Delhi to Varanasi tomorrow' or 'Patna to Mumbai'.",
            "results": [],
            "connecting": [],
            "search_url": url_for("booking.search_trains"),
        })

    from_stn = Station.query.filter_by(code=from_code).first()
    to_stn = Station.query.filter_by(code=to_code).first()
    all_trains = Train.query.filter_by(is_active=True).all()
    running = [tr for tr in all_trains if travel_date_val and train_runs_on_date(tr.runs_on, travel_date_val)]

    direct_results = []
    for train in running:
        stops = {s.station_id: s for s in train.stops}
        if from_stn.id in stops and to_stn.id in stops:
            f_s = stops[from_stn.id]
            t_s = stops[to_stn.id]
            if f_s.stop_order < t_s.stop_order:
                dist = max(10, t_s.distance_from_source - f_s.distance_from_source)
                dep = f_s.departure_time or f_s.arrival_time
                arr = t_s.arrival_time or t_s.departure_time
                dur = calc_duration(dep, arr, f_s.day, t_s.day)

                # Pick matching class or lowest fare class
                target_classes = [
                    c for c in train.classes
                    if parsed["class_type"] == "ALL" or c.class_type == parsed["class_type"]
                ] or train.classes
                best_tc = min(target_classes, key=lambda c: c.fare_per_km)
                fare = calculate_fare(dist, best_tc.class_type, train.train_type, best_tc.base_fare, best_tc.fare_per_km)["total"]
                avail = get_availability_summary(best_tc, travel_date_val, train.train_type, f_s.stop_order, t_s.stop_order)
                direct_results.append({
                    "number": train.number,
                    "name": train.name,
                    "dep": dep,
                    "arr": arr,
                    "duration": dur,
                    "class_type": best_tc.class_type,
                    "fare": fare,
                    "availability": avail["label"],
                })

    if parsed["sort_by"] == "cheapest":
        direct_results.sort(key=lambda r: r["fare"])

    connecting = []
    if not direct_results:
        conns = find_connecting_routes(running, from_stn.id, to_stn.id)
        for c in conns:
            connecting.append({
                "train1": f"{c['train1'].number} {c['train1'].name}",
                "train2": f"{c['train2'].number} {c['train2'].name}",
                "hub": f"{c['hub_station'].name} ({c['hub_station'].code})",
                "dep": c["orig_dep"],
                "arr": c["dest_arr"],
            })

    search_url = url_for(
        "booking.search_trains",
        from_station=from_code,
        to_station=to_code,
        travel_date=travel_date_str,
        class_type=parsed["class_type"],
    )

    if direct_results:
        summary = f"Found {len(direct_results)} direct train(s) from {from_stn.name} ({from_code}) to {to_stn.name} ({to_code}) on {travel_date_str}."
    elif connecting:
        summary = f"No direct train found for {from_code} → {to_code}, so I found {len(connecting)} smart 1-stop connecting route(s)!"
    else:
        summary = f"No trains operate between {from_code} and {to_code} on {travel_date_str}."

    return jsonify({
        "reply": summary,
        "results": direct_results[:4],
        "connecting": connecting,
        "search_url": search_url,
    })


@api_bp.route("/chat", methods=["GET", "POST"])
@limiter.limit("30 per minute")
def chat_concierge():
    history = session.get("rail_chat_history", [])

    if request.method == "GET":
        return jsonify({
            "history": history,
            "suggestions": DEFAULT_SUGGESTIONS,
        })

    payload = request.get_json(silent=True) or {}
    if payload.get("reset"):
        session["rail_chat_history"] = []
        session.modified = True
        return jsonify({
            "reply": "Conversation cleared! Ask me for trains, 10-digit PNRs, Tatkal/Senior quotas, refunds, or coupons.",
            "cards": [],
            "links": [],
            "suggestions": DEFAULT_SUGGESTIONS,
            "source": "local",
        })

    message = (payload.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Please enter a question or route query."}), 400

    res = ask_railease_chatbot(message, history, current_app.config)

    history.append({"role": "user", "text": message})
    history.append({
        "role": "bot",
        "text": res["reply"],
        "cards": res["cards"],
        "links": res["links"],
        "context": res["context"],
    })
    if len(history) > 12:
        history = history[-12:]
    session["rail_chat_history"] = history
    session.modified = True

    return jsonify(res)


@api_bp.route("/stations", methods=["GET"])
@limiter.limit("120 per minute")
def search_stations_api():
    q = (request.args.get("q") or "").strip()
    if not q:
        rows = Station.query.order_by(Station.name).limit(20).all()
    else:
        like_q = f"%{q}%"
        prefix_q = f"{q}%"
        priority = case(
            (Station.code.ilike(q), 0),
            (Station.code.ilike(prefix_q), 1),
            (Station.name.ilike(prefix_q), 2),
            (Station.name.ilike(like_q), 3),
            else_=4,
        )
        rows = (
            Station.query.filter(
                or_(
                    Station.code.ilike(like_q),
                    Station.name.ilike(like_q),
                    Station.state.ilike(like_q),
                )
            )
            .order_by(priority, Station.name)
            .limit(25)
            .all()
        )
    return jsonify([
        {
            "code": s.code,
            "name": s.name,
            "zone": s.zone or "IR",
            "state": s.state or "",
        }
        for s in rows
    ])
