# RailEase — Digital Railway Reservation & Operations System

🌐 **Live Demo:** [https://railease-9y36.onrender.com](https://railease-9y36.onrender.com)

A full-stack Flask web application modeling real Indian Railways (IRCTC) workflows with a Pearl Canvas / Ink Navy / Saffron Pulse UI, AI-powered multi-turn Gemini chatbot concierge, live Indian Railways RapidAPI integration, and strict SQLite transactional integrity.

## Key Features

### Passenger Portal
- **Station Autocomplete & Express Search:** Keyboard/mouse searchable typeahead across 15+ major Indian junctions, weekday filtering (`runs_on`), direct routes + AI 1-stop connecting route discovery.
- **IRCTC Quotas (`GN`, `TQ`, `LD`, `SS`):** General, Tatkal (regulated surcharge + promo coupon restriction), Ladies (Female / child < 12 validation), and Senior Citizen (60+ / Female 58+ eligibility + Lower Berth priority).
- **Smart Coach Allocation Engine:** Segment-aware seat reuse (`NDLS → CNB` leaves `CNB → HWH` open), multi-passenger bay clustering, and automatic Senior Citizen Lower Berth prioritization.
- **7-Minute Temporary Seat Hold & UPI Checkout:** Locks inventory during checkout via `SeatHold` with a live countdown timer, explicit hold release (`POST /release-hold`), per-user coupon enforcement (`RAIL10`, `FESTIVE20`, `FIRST50`), Dynamic UPI QR, and Direct VPA verification.
- **RAC / Waitlist Auto-Promotion & ERS PDF:** Live logistic AI confirmation probability odds, automatic RAC→CNF promotion on cancellations, and Code128 barcode + QR ERS PDF generation (`reportlab`).
- **Saved Passenger Master List (`/profile`):** Store frequent co-travelers for 1-click auto-fill during booking.
- **Live PNR Status (`/pnr`) & Timetable Lookup (`/train-schedule`):** Checks local RailEase bookings/fleet first, and pulls live Indian Railways PNRs, schedules, and trains-between-stations when `RAPIDAPI_KEY` is configured.
- **RailMadad 24×7 Grievance Portal (`/railmadad`):** Automated urgency triage (`CRITICAL`/`HIGH`/`NORMAL`/`LOW`), sentiment tagging, and Controller draft replies.
- **Floating Multi-Turn AI Concierge ("Ask RailEase AI"):** Accessible on every passenger page via `POST /api/chat`, supporting multi-turn route follow-ups, PNR checks, complaint tracking, quota/refund FAQs, active coupons, and optional Google **Gemini API** (`gemini-3.1-flash-lite-preview`) grounding.

### Railway Staff Console (`/admin/login`)
- **Operations Dashboard & Audit (`/admin`, `/admin/charts`):** Prepare Final Departure Charts (auto-promoting eligible RAC/WL, assigning shared Side Lower berths to remaining RAC, auto-refunding leftover WL bookings with ₹0 clerkage, and logging actions in `AdminAuditLog`).
- **Fleet, Manifest & Revenue Console (`/admin/trains`, `/admin/reservations`, `/admin/revenue`, `/admin/grievances`):** Timetable/fare editing, live manifest search, AI demand insights, and grievance resolution.

---

## Local Setup

```bash
pip install -r requirements.txt
copy .env.example .env   # Add your optional RAPIDAPI_KEY and GEMINI_API_KEY
flask db upgrade
python app.py
```

Open `http://127.0.0.1:5000/`.

- **Demo Staff Accounts:** `admin` / `admin123` (Controller) • `stationmaster` / `master123` (Station Master)
- **Production Launch:** `gunicorn app:app` (also configured via [Procfile](Procfile)).

## Architecture & Security
- **Blueprints:** Modular routes in `routes/` (`auth.py`, `booking.py`, `grievance.py`, `admin.py`, `api.py`).
- **Database & Migrations:** SQLAlchemy models in `models.py` with Alembic migrations in `migrations/`.
- **Security Controls:** Flask-WTF CSRF protection on all forms and JSON mutations, Flask-Limiter rate limits, security captcha on auth flows, `POST`-only state mutations, HTTPOnly cookies, and automatic `.env` secret loading (excluded via `.gitignore`).
