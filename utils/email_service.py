"""
Automated Booking Confirmation & Cancellation Email / SMS Notification Service.

If SMTP credentials (MAIL_USERNAME, MAIL_PASSWORD) are configured in Config / env,
attempts real SMTP email delivery. Always logs structured Email & SMS notifications
to console and returns full payload for persisting in NotificationLog.
"""

import logging
import smtplib
from email.message import EmailMessage
from datetime import datetime

logger = logging.getLogger("RailEase.Notifications")


def _try_send_smtp(to_email: str, subject: str, body: str, mail_cfg: dict | None) -> str:
    """Attempt real SMTP delivery if credentials are configured; otherwise log demo mode."""
    if not mail_cfg or not mail_cfg.get("MAIL_USERNAME") or not mail_cfg.get("MAIL_PASSWORD"):
        return "DISPATCHED (In-App + Console Log)"

    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = mail_cfg["MAIL_USERNAME"]
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(mail_cfg.get("MAIL_SERVER", "smtp.gmail.com"), int(mail_cfg.get("MAIL_PORT", 587)), timeout=10) as server:
            if mail_cfg.get("MAIL_USE_TLS", True):
                server.starttls()
            server.login(mail_cfg["MAIL_USERNAME"], mail_cfg["MAIL_PASSWORD"])
            server.send_message(msg)
        return "SENT VIA SMTP"
    except Exception as exc:
        logger.warning(f"SMTP dispatch skipped/failed ({exc}); logged locally.")
        return "DISPATCHED (Logged Locally)"


def send_booking_confirmation(booking_data: dict, mail_cfg: dict | None = None) -> dict:
    """
    Dispatch an official Railway Confirmation Notification to passenger email & mobile.
    """
    pnr = booking_data.get("pnr", "N/A")
    email = booking_data.get("user_email", "N/A")
    mobile = booking_data.get("user_mobile", "N/A")
    train = f"{booking_data.get('train_number', '')} {booking_data.get('train_name', '')}"
    travel_date = booking_data.get("travel_date", "N/A")
    passengers = booking_data.get("passengers", [])

    pax_details = ""
    for p in passengers:
        pax_details += f"  - {p['name']} | {p.get('coach', '?')}/{p.get('seat_number', '?')} ({p.get('berth_type', '?')}) | {p.get('status', 'CNF')}\n"

    subject = f"[CONFIRMED] Indian Railways E-Ticket — PNR {pnr}"

    body = f"""====================================
   INDIAN RAILWAYS • RAILEASE
   Booking Confirmation Notification
====================================

PNR Number     : {pnr}
Train          : {train}
Journey Date   : {travel_date}
From           : {booking_data.get('from_station', 'N/A')}
To             : {booking_data.get('to_station', 'N/A')}
Class          : {booking_data.get('class_type', 'N/A')}
Amount Paid    : Rs. {booking_data.get('final_amount', 0):.2f}

Passenger & Berth Details:
{pax_details}
Booked on      : {datetime.now().strftime('%d-%b-%Y %H:%M:%S')}

Important:
• Carry a valid original Photo ID during the journey.
• 24x7 Assistance: RailMadad Helpline 139 | RPF 182
====================================
"""

    delivery_status = _try_send_smtp(email, subject, body, mail_cfg)
    logger.info(f"\nEMAIL TO: {email} | SMS TO: {mobile} | STATUS: {delivery_status}\n{body}")
    print(f"\n{'='*50}")
    print(f"Email Confirmation [{delivery_status}] -> {email}")
    print(f"SMS Confirmation -> {mobile}")
    print(f"PNR: {pnr} | Train: {train}")
    print(f"{'='*50}\n")

    return {
        "status": delivery_status,
        "email": email,
        "mobile": mobile,
        "subject": subject,
        "body": body,
        "timestamp": datetime.now().isoformat(),
    }


def send_cancellation_notification(booking_data: dict, refund_info: dict, mail_cfg: dict | None = None) -> dict:
    """Dispatch a cancellation + automated clerkage refund notification."""
    pnr = booking_data.get("pnr", "N/A")
    email = booking_data.get("user_email", "N/A")
    mobile = booking_data.get("user_mobile", "N/A")

    subject = f"[CANCELLED] Indian Railways Ticket Refund — PNR {pnr}"
    body = f"""====================================
   INDIAN RAILWAYS • RAILEASE
   Ticket Cancellation & Refund Notice
====================================

PNR Number     : {pnr}
Status         : CANCELLED
Original Fare  : Rs. {refund_info.get('original_fare', 0):.2f}
Clerkage Fee   : Rs. {refund_info.get('clerkage_fee', 0):.2f}
Refund Amount  : Rs. {refund_info.get('refund_amount', 0):.2f}

Refund will be credited to your original UPI account within 5-7 business days.
====================================
"""

    delivery_status = _try_send_smtp(email, subject, body, mail_cfg)
    logger.info(f"\nCANCELLATION EMAIL TO: {email} | STATUS: {delivery_status}\n{body}")
    print(f"\nCancellation notification [{delivery_status}] -> {email} | PNR: {pnr}")

    return {
        "status": delivery_status,
        "email": email,
        "mobile": mobile,
        "subject": subject,
        "body": body,
        "timestamp": datetime.now().isoformat(),
    }
