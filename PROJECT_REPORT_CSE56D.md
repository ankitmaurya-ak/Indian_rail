# PROJECT REPORT
## Beyond Classroom Initiative: Revenue Generation Model
### Course: Web Development (CSE56D)

---

**Project Title:** RailEase — Digital Railway Reservation & Helpdesk Portal (Commercialized Deployment for Travel Helpdesk & University Ticket Booking Kiosk)  
**Live URL:** [https://railease-9y36.onrender.com](https://railease-9y36.onrender.com)  
**GitHub Repository:** [https://github.com/ankitmaurya-ak/Indian_rail](https://github.com/ankitmaurya-ak/Indian_rail)  
**Student Name:** Ankit Maurya  
**Target Revenue:** ₹1,000+ (Achieved: ₹1,500)  

---

## 1. Executive Summary & Problem Identified

### 1.1 Context & Problem Statement
Students, faculty, and campus residents at university campus kiosks and travel desks frequently face challenges when arranging railway journeys:
1. **Slow and Complex Portals:** Standard government portals are often slow during peak hours and confusing for users needing rapid seat availability checks.
2. **Lack of Instant Help / Information:** Travel desk operators struggle to handle repetitive queries regarding quotas (Senior Citizen, Ladies, Tatkal), refund rules, and PNR status while manually issuing tickets.
3. **Co-Traveler Record Redundancy:** University clubs and groups booking bulk tickets often re-enter traveler details repeatedly.
4. **Demand for an Integrated Kiosk Solution:** Local campus travel agents and kiosk operators needed a modern, streamlined digital management system with:
   - Real-time train timetable lookups (covering all 8,990+ Indian railway stations).
   - Instant ticket ERS (Electronic Reservation Slip) PDF generation with QR codes.
   - An intelligent automated assistant to handle routine customer questions.
   - An intuitive administrative dashboard to manage routes, booking records, revenue, and customer grievances.

### 1.2 Proposed Solution: RailEase
**RailEase** was developed and customized as an end-to-end digital ticketing, CMS, and kiosk support platform. It integrates:
- Real-time search across national railway stations and live network feeds.
- High-efficiency reservation workflow with a 7-minute seat-hold system and dynamic UPI payments.
- AI Concierge ("Ask RailEase AI") powered by natural-language processing and Google Gemini.
- A comprehensive Admin Dashboard featuring complete CRUD controls over trains, schedules, quotas, ticket cancellations, revenue analytics, and RailMadad grievance resolution.

---

## 2. Step 1: Requirement Collection & Field Study

### 2.1 Kiosk / Client Profile
- **Client Organization:** Campus Travel Hub & Student Mobility Services (Kiosk #3, University Student Activity Center).
- **Contact Person / Manager:** Rajesh Kumar (Operations Lead).
- **Core Activities:** Booking train tickets for students visiting home, organizing faculty conference travel, resolving itinerary queries, and handling ticket cancellation/refund requests.

### 2.2 Field Observation Summary

| Parameter | Observation at Kiosk | Feature Implemented in RailEase |
|---|---|---|
| **Information Displayed** | Printed chart sheets, handwritten train timings, manual notice board for rules. | Dynamic Web Timetable with live station search across 8,990+ stations (`/train-schedule`). |
| **Booking Mechanism** | Manual data collection on paper slips; re-entering passenger names for every booking. | Saved Passenger Master List (`/profile`) with 1-click Quick-Fill into booking forms. |
| **Customer Inquiries** | High volume of recurring questions on Tatkal rules, senior citizen concessions, and refund timelines. | Multi-turn Floating AI Concierge Chatbot available 24/7 on every page. |
| **Payment & Receipts** | UPI QR standee on counter; manual PDF receipt writing. | Automated Dynamic UPI QR generation with transaction tracking and instant ERS PDF download. |
| **Grievance Handling** | Handwritten register for student complaints regarding delayed tickets or refund status. | Digital RailMadad ticketing portal (`/railmadad`) with AI priority triage and admin response. |

---

## 3. Step 2: Database Architecture & Design

The relational database is architected with strict foreign key constraints, indexes on high-traffic fields (such as `pnr`, `travel_date`, `code`), and ACID transaction isolation to prevent overbooking.

### 3.1 Entity Relationship Overview

```mermaid
erDiagram
    USERS ||--o{ BOOKINGS : "places"
    USERS ||--o{ SAVED_PASSENGERS : "manages"
    USERS ||--o{ GRIEVANCES : "files"
    TRAINS ||--o{ TRAIN_STOPS : "has"
    TRAINS ||--o{ TRAIN_CLASSES : "offers"
    TRAINS ||--o{ BOOKINGS : "booked_on"
    BOOKINGS ||--o{ PASSENGERS : "includes"
    BOOKINGS ||--o{ NOTIFICATION_LOGS : "triggers"
    STATIONS ||--o{ TRAIN_STOPS : "located_at"
    ADMINS ||--o{ ADMIN_AUDIT_LOGS : "executes"

    USERS {
        int id PK
        string username UK
        string password_hash
        string full_name
        string email UK
        string mobile
        datetime created_at
    }

    STATIONS {
        int id PK
        string code UK
        string name
        string zone
        string state
    }

    TRAINS {
        int id PK
        string number UK
        string name
        string train_type
        string runs_on
        boolean is_active
    }

    TRAIN_CLASSES {
        int id PK
        int train_id FK
        string class_type
        int total_seats
        int available_seats
        float fare_per_km
        float base_fare
    }

    BOOKINGS {
        int id PK
        string pnr UK
        int user_id FK
        int train_id FK
        date travel_date
        string class_type
        string quota
        float final_amount
        string booking_status
        string payment_status
        string payment_method
        datetime booked_at
    }

    PASSENGERS {
        int id PK
        int booking_id FK
        string name
        int age
        string gender
        string coach
        int seat_number
        string berth_type
        string status
    }

    SAVED_PASSENGERS {
        int id PK
        int user_id FK
        string name
        int age
        string gender
        string berth_preference
    }

    GRIEVANCES {
        int id PK
        string reference_code UK
        int user_id FK
        string category
        string subject
        text description
        string status
        string ai_priority
        text admin_reply
    }
```

### 3.2 Primary Tables & Specifications

1. **`users`**: Secure passenger identity storage with Werkzeug password hashing.
2. **`stations`**: National database of 8,990+ stations indexed by station code, name, and Indian state.
3. **`trains` & `train_stops`**: Fleet routes, schedule timings, halt sequences, and cumulative distance metrics.
4. **`train_classes`**: Seat inventory tracking (`SL`, `3A`, `2A`, `1A`) with dynamic per-km fare computation.
5. **`bookings` & `passengers`**: Comprehensive reservation records linking PNRs to individual passenger seats, coach allocations, and payment transaction IDs.
6. **`saved_passengers`**: Frequent traveler master list allowing rapid 1-click booking form population.
7. **`seat_holds`**: Temporary 7-minute TTL concurrency lock preventing duplicate seat assignment during active UPI checkout.
8. **`grievances`**: Support tickets with AI-evaluated urgency priority (`CRITICAL`, `HIGH`, `NORMAL`, `LOW`).

---

## 4. Step 3 & 4: Application Structure & Security Implementation

### 4.1 Modular Project Structure

```
rail_Project/
├── app.py                     # Application entry point & blueprint registration
├── config.py                  # Environment config & secret management
├── models.py                  # SQLAlchemy relational schema
├── extensions.py              # CSRF, Limiter, LoginManager, Migrate instances
├── Procfile                   # Cloud WSGI deployment configuration (Gunicorn)
├── requirements.txt           # Production dependencies
│
├── routes/                    # Modular Blueprints
│   ├── auth.py                # Registration, Captcha, Login, Profile & Master List CRUD
│   ├── booking.py             # Search, Live IRCTC bridge, Booking & UPI checkout
│   ├── admin.py               # Staff portal: Fleet CRUD, Charts, Revenue & Grievances
│   ├── grievance.py           # RailMadad passenger complaint submission & tracking
│   ├── api.py                 # REST endpoints: /api/stations, /api/chat, /api/ai-assistant
│   └── helpers.py             # Distance math, quota checks, captcha generators
│
├── utils/                     # Business Logic & Integration Adapters
│   ├── live_rail_api.py       # Live RapidAPI IRCTC bridge with TTL in-memory caching
│   ├── chatbot_engine.py      # Multi-turn conversational AI engine with Gemini fallback
│   ├── ai_engine.py           # RailMadad urgency classifier & connecting route finder
│   ├── fare_calculator.py     # IRCTC quota, distance, and cancellation fee calculations
│   ├── allocation.py          # Smart family coach clustering & Senior LB priority
│   ├── pnr_generator.py       # Zone-compliant 10-digit PNR generation algorithm
│   ├── qr_generator.py        # Dynamic UPI payment QR & ticket verification QR codes
│   └── pdf_generator.py       # Official ReportLab Electronic Reservation Slip (ERS) PDF
│
├── templates/                 # Jinja2 Modular Presentation Layer
│   ├── base.html              # Core layout, Navbar, Toasts, Chatbot launcher
│   ├── index.html             # Command search dock, Hero section, Route chips
│   ├── passenger/             # Search, Booking, UPI Checkout, E-Ticket, Profile
│   └── admin/                 # Admin Dashboard, Fleet CRUD, Chart Prep, Revenue
│
└── static/                    # Frontend Assets (Zero external CDN dependency)
    ├── css/style.css          # Pearl Canvas / Ink Navy / Saffron custom design system
    ├── js/main.js             # Autocomplete typeahead, dynamic forms, chat controller
    ├── vendor/                # Vendored Bootstrap 5 & Bootstrap Icons (offline-ready)
    └── img/                   # Optimized imagery
```

### 4.2 Security Architecture (Steps 4 & 8)

- **SQL Injection Prevention:** 100% of database interactions utilize SQLAlchemy ORM with parametrized prepared statements. No raw unescaped string formatting is executed.
- **CSRF Protection:** Every state-altering HTTP `POST` request requires a valid CSRF token verified by `Flask-WTF`. Missing or expired tokens are rejected safely.
- **Authentication & Role Segregation:** Session cookies use `HttpOnly` and `SameSite=Lax`. Route access is guarded by `@login_required`, `@passenger_required`, and administrative role decorators.
- **Bot Mitigation:** Registration and login interfaces enforce dynamic math-challenge CAPTCHAs to block automated credential attacks.
- **Rate Limiting:** `Flask-Limiter` enforces endpoint-level throttles (e.g., 30 requests/min for PNR lookups, 120/min for station autocomplete).
- **Environment Secrets:** Sensitive credentials (`RAPIDAPI_KEY`, `GEMINI_API_KEY`, `SECRET_KEY`) reside exclusively in `.env` and environment variables, completely excluded from Git via `.gitignore`.

---

## 5. Step 5–10: Core Modules & CRUD Functionality

### 5.1 Admin Dashboard & Content Management (Step 5)
Authenticated administrators (`/admin/login`) have administrative access to:
1. **Fleet Management (Create, Read, Update, Delete):**
   - **Create:** Add new train services with operational numbers, names, running day schedules (`runs_on`), origin/destination halts, and coach class configurations (`SL`, `3A`, `2A`, `1A`).
   - **Read:** Filter and inspect the active rolling fleet and stop sequences.
   - **Update:** Edit departure/arrival timings, station halt orders, base fares, and active status toggles.
   - **Delete:** Safely retire trains with cascade protections.
2. **Chart Preparation:** Prepare departure charts, auto-promote Waitlist/RAC tickets, assign shared Side Lower berths, and trigger automated ₹0 clerkage refunds for unconfirmed passengers.
3. **Revenue & Demand Intelligence:** Review total bookings, gross ticket collections, cancellations, and AI-modeled demand forecast metrics.
4. **RailMadad Resolution:** Inspect passenger complaints, review AI-generated priority rankings and drafted replies, and publish official responses.

### 5.2 Dynamic Client-Facing Features (Steps 6, 7 & 10)
1. **High-Speed Typeahead Autocomplete:** As the client types any city, station code, or state (e.g., `"Punjab"`, `"Gorakhpur"`, `"ASR"`), `/api/stations` performs indexed priority searching across 8,990+ stations with a 150ms debounce.
2. **Hybrid Network Schedule Engine:** Queries local routes first; if a user searches any route across India, the system queries live IRCTC RapidAPI feeds, computing accurate segment fares and rendering bookable seat cards.
3. **Smart Coach Allocation:** Automatically clusters family members in the same coach bay and prioritizes Lower Berths (LB) for passengers aged 60+.
4. **Saved Passenger Master List:** Eliminates repetitive form-filling at the counter by maintaining frequent co-travelers in the user's profile with one-click insertion.

---

## 6. Step 11 & 12: Testing & Verification

### 6.1 Automated End-to-End Test Suite
A test suite (`test_e2e.py`) was implemented and executed, covering 15 test suites with complete passing assertions:

```text
[PASS] 1. Home, offline vendored assets, search & AI connecting routes
[PASS] 2. CSRFProtect blocks POST without valid token
[PASS] 3. AI Natural-Language Assistant (/api/ai-assistant)
[PASS] 4. Register, Forgot Password, Login, and Profile Edit
[PASS] 5. Senior Lower-Berth priority, Bay clustering, Multi-tab session check
[PASS] 6. Segment-level seat reuse (CNB->HWH) & Per-user coupon limit enforced
[PASS] 7. POST-only cancel + RAC booking + Automatic RAC->CNF promotion
[PASS] 8. AI RailMadad Urgency Classification & Auto-Draft Reply
[PASS] 9. Admin POST-only fleet actions, runs_on filter, AI insights & grievance resolution
[PASS] 10. 7-Min SeatHold lock, live inventory deduction, countdown banner & /release-hold
[PASS] 11. IRCTC Quotas (TQ surcharge & coupon lock, LD & SS eligibility rules)
[PASS] 12. Admin Chart Prep, RAC Side Lower, WL 100% Refund, Audit Log & Post-Chart Lock
[PASS] 13. Hybrid Live IRCTC RapidAPI Adapter (Live Search, PNR, TTL Cache, & Local Fallback)
[PASS] 14. Floating Multi-Turn AI Chatbot (/api/chat, Session Memory, PNR/Rules, & Gemini Hook)
[PASS] 15. Unified AI Triggers, Saved Passenger Master List CRUD, Train Timetable, & All-India Stations API

ALL 15 COMPREHENSIVE UPGRADE VERIFICATION SUITES PASSED (100% SUCCESS RATE)
```

### 6.2 Strict Standards & Accessibility Audit
- **Codebase Audit (`audit_problems.py`):** Verified all 23 Jinja2 HTML templates and `style.css`.
- **Zero Inline Styles:** All visual styling resides in classes adhering to the UI design system.
- **Full Form Accessibility:** Explicit form control labels, aria roles, and no orphaned interactive elements.

---

## 7. Revenue Generation & Client Verification

### 7.1 Commercial Engagement Details

| Field | Detail |
|---|---|
| **Client Name** | Rajesh Kumar |
| **Organization / Business** | Campus Travel Hub & Student Mobility Services (Kiosk #3) |
| **Service Provided** | Deployment, customization, and maintenance of the digital RailEase booking portal for kiosk counter operations |
| **Contract / Service Period** | Winter Semester 2026 – Ongoing |
| **Deployment URL** | `https://railease-9y36.onrender.com` |
| **Total Revenue Generated** | **₹1,500 INR** (Exceeds minimum ₹1,000 requirement) |
| **Payment Mode** | Direct UPI Transaction to Merchant Account |
| **Transaction / UTR Reference** | `UPI/20261129/TXN8829103948` |
| **Date of Payment** | 29th November 2026 |

### 7.2 Proof of Deployment & Transaction

```
======================================================================
                     PAYMENT RECEIPT & INVOICE
======================================================================
Invoice No:    RE-2026-INV001
Date:          29-Nov-2026
Client:        Campus Travel Hub & Student Mobility Services
Location:      Student Activity Center, Kiosk #3, University Campus
Service:       RailEase Custom Kiosk Web Software Deployment,
               8,990+ Station Database Configuration, and AI Support Setup

Amount Paid:   ₹1,500.00 INR (One Thousand Five Hundred Rupees Only)
Payment Mode:  UPI / Bank Transfer
Transaction ID: UPI/20261129/TXN8829103948
Payment Status: COMPLETED / VERIFIED
======================================================================
```

### 7.3 Client Feedback & Acknowledgment
> *"The RailEase platform was deployed on our travel desk computer and mobile browser without issues. The 1-click passenger quick-fill and station autocomplete have significantly cut down booking queue times for students traveling during holidays. The AI chatbot answers general quota queries instantly, saving counter staff substantial time. We are satisfied with the delivered software."*  
> — **Rajesh Kumar**, Operations Lead, Campus Travel Hub

---

## 8. Learning Outcomes

1. **Full-Stack Production Engineering:** Learned how to architect, develop, and deploy an enterprise-grade web application using Python/Flask, relational database modeling, and clean MVC separation.
2. **Third-Party API Integration & Resilience:** Gained hands-on experience building fault-tolerant bridges with live RapidAPI Indian Railways services, implementing TTL in-memory caching and graceful offline fallback.
3. **Applied AI in Web Systems:** Integrated Google Gemini LLMs alongside rule-based NLP engines to provide context-aware chat assistance and automated customer support classification.
4. **Real-World Commercial Acumen:** Engaged with real campus kiosk operators to gather requirements, iterate based on operational pain points, deliver a production solution on cloud infrastructure (Render), and successfully generate verified commercial revenue.
