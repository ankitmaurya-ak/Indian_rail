"""
Hybrid Live Indian Railways API Adapter (RapidAPI) with TTL Caching & Graceful Fallback.
Supports `irctc-indian-railway-pnr-status.p.rapidapi.com` (`Trains Between Stations` & `Get PNR Status`).
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

_CACHE: dict[str, tuple[float, dict]] = {}
_TRAINS_TTL_SEC = 300
_PNR_TTL_SEC = 120
_DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def clear_live_cache() -> None:
    _CACHE.clear()


def _format_dd_mm_yyyy(date_str: str) -> str:
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").strftime("%d-%m-%Y")
    except (ValueError, AttributeError):
        return date_str or ""


def _parse_running_days(raw_train: dict) -> str:
    runs_on = raw_train.get("runs_on")
    if isinstance(runs_on, list) and runs_on:
        return ", ".join(str(d) for d in runs_on)
    if isinstance(runs_on, str) and runs_on.strip():
        return runs_on.strip()
    bitmask = str(raw_train.get("running_days", "")).strip()
    if len(bitmask) == 7 and set(bitmask) <= {"0", "1"}:
        days = [_DAY_NAMES[i] for i, flag in enumerate(bitmask) if flag == "1"]
        return "Daily" if len(days) == 7 else (", ".join(days) or "Scheduled")
    return "Scheduled"


def _normalize_time(val: str) -> str:
    s = str(val or "").strip()
    if "." in s and ":" not in s and len(s) <= 5:
        parts = s.split(".", 1)
        if len(parts[0]) <= 2 and len(parts[1]) == 2 and parts[0].isdigit() and parts[1].isdigit():
            return f"{parts[0].zfill(2)}:{parts[1]}"
    return s or "—"


def _http_get_json(url: str, api_key: str, api_host: str, timeout: float = 5.0) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "x-rapidapi-key": api_key,
            "x-rapidapi-host": api_host,
            "Accept": "application/json",
            "User-Agent": "RailEase/2.0",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_trains_payload(payload: dict) -> list[dict]:
    """Normalize `IRCTC | INDIAN RAILWAY PNR STATUS` train-between-stations response."""
    if not isinstance(payload, dict):
        return []
    ok = payload.get("success", payload.get("status", False))
    if ok is False:
        return []
    data = payload.get("data")
    if isinstance(data, dict):
        raw_trains = data.get("trains") or data.get("trainList") or []
    elif isinstance(data, list):
        raw_trains = data
    else:
        raw_trains = payload.get("trains") or []

    results = []
    for tr in raw_trains:
        if not isinstance(tr, dict):
            continue
        num = str(tr.get("train_no") or tr.get("train_number") or tr.get("trainNumber") or "").strip()
        name = str(tr.get("train_name") or tr.get("trainName") or "Express Train").strip()
        if not num:
            continue
        results.append({
            "number": num,
            "name": name,
            "from_code": str(tr.get("from_stn_code") or tr.get("from") or tr.get("from_station_code") or "").strip(),
            "to_code": str(tr.get("to_stn_code") or tr.get("to") or tr.get("to_station_code") or "").strip(),
            "dep_time": _normalize_time(tr.get("from_time") or tr.get("from_std") or tr.get("departureTime")),
            "arr_time": _normalize_time(tr.get("to_time") or tr.get("to_sta") or tr.get("arrivalTime")),
            "duration": _normalize_time(tr.get("travel_time") or tr.get("duration") or "—"),
            "runs_on": _parse_running_days(tr),
            "classes": tr.get("class_type") or tr.get("classes") or [],
        })
    return results


def fetch_live_trains_between(
    from_code: str,
    to_code: str,
    travel_date_str: str,
    api_key: str,
    api_host: str = "irctc-indian-railway-pnr-status.p.rapidapi.com",
    trains_path: str = "/between",
    timeout: float = 5.0,
) -> dict:
    """Fetch live IRCTC trains for a route, caching responses and never raising on network failure."""
    if not api_key or not from_code or not to_code:
        return {"ok": False, "trains": [], "error": "RapidAPI key not configured."}

    from_u = from_code.strip().upper()
    to_u = to_code.strip().upper()
    dd_mm_yyyy = _format_dd_mm_yyyy(travel_date_str)
    cache_key = f"trains:{api_host}:{from_u}:{to_u}:{dd_mm_yyyy}"
    now = time.time()
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < _TRAINS_TTL_SEC:
        return cached[1]

    clean_path = trains_path if trains_path.startswith("/") else "/" + trains_path
    base = f"https://{api_host}{clean_path.rstrip('/')}"
    urls = [
        f"{base}/{from_u}/{to_u}?{urllib.parse.urlencode({'date': dd_mm_yyyy})}",
        f"https://{api_host}/trainsBetweenStations?{urllib.parse.urlencode({'from': from_u, 'to': to_u, 'date': dd_mm_yyyy})}",
        f"https://{api_host}/trainsBetweenStations?{urllib.parse.urlencode({'fromStationCode': from_u, 'toStationCode': to_u, 'dateOfJourney': travel_date_str})}",
    ]

    last_err = "Upstream API returned no trains."
    for idx, url in enumerate(urls):
        try:
            payload = _http_get_json(url, api_key, api_host, timeout=timeout)
            trains = normalize_trains_payload(payload)
            if payload.get("success") or payload.get("status") or trains:
                res = {"ok": True, "trains": trains, "error": ""}
                _CACHE[cache_key] = (now, res)
                return res
            last_err = str(payload.get("message") or payload.get("error") or last_err)
        except urllib.error.HTTPError as exc:
            last_err = f"HTTP {exc.code}"
            if exc.code not in (400, 404, 422) or idx == len(urls) - 1:
                break
        except Exception as exc:
            last_err = str(exc)
            break

    return {"ok": False, "trains": [], "error": last_err}


def normalize_pnr_payload(payload: dict, pnr: str) -> dict | None:
    """Normalize live PNR JSON from RapidAPI into template-ready fields."""
    if not isinstance(payload, dict):
        return None
    ok = payload.get("success", payload.get("status", False))
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if ok is False and not data.get("trainNumber") and not data.get("train_no"):
        return None
    if not isinstance(data, dict) or not (data.get("trainNumber") or data.get("train_no") or data.get("pnrNumber")):
        return None

    raw_pax = data.get("passengerList") or data.get("passengers") or []
    pax_list = []
    for i, p in enumerate(raw_pax, 1):
        if not isinstance(p, dict):
            continue
        pax_list.append({
            "serial": p.get("passengerSerialNumber") or i,
            "booking_status": p.get("bookingStatus") or "—",
            "current_status": p.get("currentStatus") or "—",
            "coach": p.get("currentCoachId") or p.get("bookingCoachId") or "—",
            "berth_no": p.get("currentBerthNo") or p.get("bookingBerthNo") or "—",
            "berth_code": p.get("berthCode") or "",
        })

    return {
        "pnr": str(data.get("pnrNumber") or data.get("pnr") or pnr),
        "train_number": str(data.get("trainNumber") or data.get("train_no") or "—"),
        "train_name": str(data.get("trainName") or data.get("train_name") or "Indian Railways Express"),
        "from_station": str(data.get("fromStation") or data.get("from") or "—"),
        "to_station": str(data.get("toStation") or data.get("to") or "—"),
        "journey_date": str(data.get("journeyDate") or data.get("doj") or "—"),
        "class_type": str(data.get("class") or data.get("journeyClass") or "—"),
        "quota": str(data.get("quota") or "GN"),
        "chart_status": str(data.get("chartStatus") or "Chart Status Unavailable"),
        "passengers": pax_list,
    }


def fetch_live_pnr_status(
    pnr: str,
    api_key: str,
    api_host: str = "irctc-indian-railway-pnr-status.p.rapidapi.com",
    pnr_path: str = "/getPNRStatus",
    timeout: float = 5.0,
) -> dict:
    """Query live external PNR status by 10-digit PNR with short TTL cache and safe error handling."""
    clean_pnr = (pnr or "").strip()
    if not api_key or len(clean_pnr) != 10 or not clean_pnr.isdigit():
        return {"ok": False, "pnr_data": None, "error": "RapidAPI key missing or invalid 10-digit PNR."}

    cache_key = f"pnr:{api_host}:{clean_pnr}"
    now = time.time()
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < _PNR_TTL_SEC:
        return cached[1]

    clean_path = pnr_path if pnr_path.startswith("/") else "/" + pnr_path
    urls = [
        f"https://{api_host}{clean_path.rstrip('/')}/{clean_pnr}",
        f"https://{api_host}{clean_path.rstrip('/')}?pnrNumber={clean_pnr}",
    ]

    last_err = "Unable to fetch live PNR status."
    for idx, url in enumerate(urls):
        try:
            payload = _http_get_json(url, api_key, api_host, timeout=timeout)
            pnr_data = normalize_pnr_payload(payload, clean_pnr)
            if pnr_data:
                res = {"ok": True, "pnr_data": pnr_data, "error": ""}
                _CACHE[cache_key] = (now, res)
                return res
            last_err = str(payload.get("message") or payload.get("error") or last_err)
        except urllib.error.HTTPError as exc:
            last_err = f"HTTP {exc.code}"
            if exc.code not in (400, 404, 422) or idx == len(urls) - 1:
                break
        except Exception as exc:
            last_err = str(exc)
            break

    return {"ok": False, "pnr_data": None, "error": last_err}


def normalize_schedule_payload(payload: dict) -> dict | None:
    """Normalize live train schedule JSON from `/schedule/{trainNo}`."""
    if not isinstance(payload, dict):
        return None
    if payload.get("success", payload.get("status", False)) is False:
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or not data.get("train_no"):
        return None

    route = []
    for stop in data.get("route") or []:
        if not isinstance(stop, dict):
            continue
        route.append({
            "serial": stop.get("serial") or len(route) + 1,
            "code": str(stop.get("station_code") or "").strip(),
            "name": str(stop.get("station_name") or "").strip(),
            "arrival": _normalize_time(stop.get("arrival")),
            "departure": _normalize_time(stop.get("departure")),
            "halt_minutes": stop.get("halt_minutes") or 0,
            "distance_km": stop.get("distance_km") or "0",
            "day": stop.get("day") or "1",
            "zone": str(stop.get("zone") or "IR").strip(),
        })

    return {
        "train_no": str(data.get("train_no") or "").strip(),
        "train_name": str(data.get("train_name") or "Express").strip(),
        "from_code": str(data.get("from_stn_code") or "").strip(),
        "to_code": str(data.get("to_stn_code") or "").strip(),
        "runs_on": _parse_running_days(data),
        "total_stations": data.get("total_stations") or len(route),
        "route": route,
    }


def fetch_live_train_schedule(
    train_no: str,
    api_key: str,
    api_host: str = "irctc-indian-railway-pnr-status.p.rapidapi.com",
    schedule_path: str = "/schedule",
    timeout: float = 5.0,
) -> dict:
    """Fetch complete live train timetable by 5-digit train number with 10-min TTL cache."""
    clean_no = (train_no or "").strip()
    if not api_key or not clean_no.isdigit():
        return {"ok": False, "schedule": None, "error": "RapidAPI key missing or invalid train number."}

    cache_key = f"sched:{api_host}:{clean_no}"
    now = time.time()
    cached = _CACHE.get(cache_key)
    if cached and now - cached[0] < 600:
        return cached[1]

    clean_path = schedule_path if schedule_path.startswith("/") else "/" + schedule_path
    url = f"https://{api_host}{clean_path.rstrip('/')}/{clean_no}"
    try:
        payload = _http_get_json(url, api_key, api_host, timeout=timeout)
        sched = normalize_schedule_payload(payload)
        if sched:
            res = {"ok": True, "schedule": sched, "error": ""}
            _CACHE[cache_key] = (now, res)
            return res
        return {"ok": False, "schedule": None, "error": str(payload.get("message") or "Train not found.")}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "schedule": None, "error": f"HTTP {exc.code}"}
    except Exception as exc:
        return {"ok": False, "schedule": None, "error": str(exc)}
