"""
Official Electronic Reservation Slip (ERS) PDF Generator.

Generates IRCTC-style printable e-tickets with:
- Indian Railways / RailEase bilingual header (using NirmalaUI Unicode font with Helvetica fallback)
- PNR, train details, departure/arrival/duration, journey info
- Passenger manifest with coach/berth/status
- Fare breakdown
- PNR QR Code & Code128 Barcode
- Valid ID rules & RailMadad helplines
"""

import io
import os
import qrcode
import barcode
from barcode.writer import ImageWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

NAVY = HexColor("#1a237e")
ORANGE = HexColor("#e65100")
LIGHT_BG = HexColor("#f5f5f5")
SUCCESS_GREEN = HexColor("#2e7d32")
WHITE = colors.white

_FONT_REG = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"
_RUPEE = "Rs. "
_HEADER_TITLE = "INDIAN RAILWAYS  •  RAILEASE"

# Register Windows Unicode font (supports Devanagari + Rupee symbol ₹) when available
_NIRMALA_PATH = r"C:\Windows\Fonts\Nirmala.ttc"
if os.path.exists(_NIRMALA_PATH):
    try:
        pdfmetrics.registerFont(TTFont("NirmalaUI", _NIRMALA_PATH, subfontIndex=0))
        pdfmetrics.registerFont(TTFont("NirmalaUI-Bold", _NIRMALA_PATH, subfontIndex=1))
        _FONT_REG = "NirmalaUI"
        _FONT_BOLD = "NirmalaUI-Bold"
        _RUPEE = "₹"
        _HEADER_TITLE = "भारतीय रेल  •  INDIAN RAILWAYS"
    except Exception:
        pass


def _generate_barcode_image(pnr: str) -> io.BytesIO:
    """Generate a Code128 barcode for the PNR."""
    code128 = barcode.get_barcode_class("code128")
    bc = code128(pnr, writer=ImageWriter())
    buffer = io.BytesIO()
    bc.write(buffer, options={"module_width": 0.3, "module_height": 8, "font_size": 8, "text_distance": 2})
    buffer.seek(0)
    return buffer


def _generate_qr_image(booking_data: dict) -> io.BytesIO:
    """Generate a PNR verification QR code image buffer."""
    qr_payload = (
        f"RAILEASE-ERS|PNR:{booking_data.get('pnr', '')}"
        f"|TRAIN:{booking_data.get('train_number', '')}"
        f"|DATE:{booking_data.get('travel_date', '')}"
        f"|CLASS:{booking_data.get('class_type', '')}"
    )
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=5, border=2)
    qr.add_data(qr_payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1a237e", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def generate_ticket_pdf(booking_data: dict) -> io.BytesIO:
    """
    Generate a complete Electronic Reservation Slip (ERS) PDF ticket.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="TitleNavy", fontSize=15, textColor=NAVY, alignment=TA_CENTER, spaceAfter=3, fontName=_FONT_BOLD))
    styles.add(ParagraphStyle(name="SubTitle", fontSize=11, textColor=ORANGE, alignment=TA_CENTER, spaceAfter=6, fontName=_FONT_BOLD))
    styles.add(ParagraphStyle(name="SectionHead", fontSize=11, textColor=NAVY, alignment=TA_LEFT, spaceAfter=4, fontName=_FONT_BOLD))
    styles.add(ParagraphStyle(name="NormalInfo", fontSize=9, alignment=TA_LEFT, spaceAfter=2, fontName=_FONT_REG, leading=13))
    styles.add(ParagraphStyle(name="SmallMuted", fontSize=8, textColor=colors.grey, alignment=TA_CENTER, spaceAfter=2, fontName=_FONT_REG))

    elements = []

    # ── Header ──────────────────────────────────────────────────────────────
    elements.append(Paragraph(_HEADER_TITLE, styles["TitleNavy"]))
    elements.append(Paragraph("Official Electronic Reservation Slip (ERS) / e-Ticket", styles["SubTitle"]))
    elements.append(Spacer(1, 3 * mm))

    # ── PNR & Booking Info ──────────────────────────────────────────────────
    dep_str = booking_data.get("departure_time") or "As per schedule"
    arr_str = booking_data.get("arrival_time") or "As per schedule"
    info_data = [
        ["PNR Number", booking_data.get("pnr", ""), "Booking Date", booking_data.get("booked_at", "")],
        ["Train No. / Name", f"{booking_data.get('train_number', '')} / {booking_data.get('train_name', '')}", "Class", booking_data.get("class_type", "")],
        ["From Station", booking_data.get("from_station", ""), "To Station", booking_data.get("to_station", "")],
        ["Journey Date", booking_data.get("travel_date", ""), "Scheduled Dep / Arr", f"{dep_str} -> {arr_str}"],
        ["Booking Status", booking_data.get("booking_status", "CONFIRMED"), "Payment Mode", booking_data.get("payment_method", "UPI")],
    ]
    info_table = Table(info_data, colWidths=[85, 165, 90, 165])
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), NAVY),
        ("BACKGROUND", (2, 0), (2, -1), NAVY),
        ("TEXTCOLOR", (0, 0), (0, -1), WHITE),
        ("TEXTCOLOR", (2, 0), (2, -1), WHITE),
        ("FONTNAME", (0, 0), (-1, -1), _FONT_REG),
        ("FONTNAME", (0, 0), (0, -1), _FONT_BOLD),
        ("FONTNAME", (2, 0), (2, -1), _FONT_BOLD),
        ("FONTNAME", (1, 0), (1, 0), _FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 5 * mm))

    # ── Passenger Table ─────────────────────────────────────────────────────
    elements.append(Paragraph("Passenger Manifest & Berth Allocation", styles["SectionHead"]))
    pax_header = ["S.No", "Name", "Age", "Gender", "Coach", "Berth No.", "Berth Type", "Status"]
    pax_rows = [pax_header]
    for i, p in enumerate(booking_data.get("passengers", []), 1):
        pax_rows.append([
            str(i),
            p.get("name", ""),
            str(p.get("age", "")),
            p.get("gender", ""),
            p.get("coach", ""),
            str(p.get("seat_number", "")),
            p.get("berth_type", ""),
            p.get("status", "CNF"),
        ])

    pax_table = Table(pax_rows, colWidths=[30, 125, 35, 50, 45, 55, 75, 50])
    pax_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), _FONT_REG),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, LIGHT_BG]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(pax_table)
    elements.append(Spacer(1, 5 * mm))

    # ── Fare Breakdown + QR Code Side by Side ───────────────────────────────
    elements.append(Paragraph("Fare Breakdown & Digital Verification", styles["SectionHead"]))
    fare = booking_data.get("fare_breakdown", {})
    fare_rows = [
        ["Base Fare (per passenger)", f"{_RUPEE}{fare.get('base_fare', 0):.2f}"],
        ["Superfast / Train Surcharge", f"{_RUPEE}{fare.get('surcharge', 0):.2f}"],
        ["Reservation Charge", f"{_RUPEE}{fare.get('reservation_charge', 0):.2f}"],
        ["GST (5%)", f"{_RUPEE}{fare.get('gst', 0):.2f}"],
        ["Passengers", f"x {len(booking_data.get('passengers', []))}"],
        ["Total Gross Fare", f"{_RUPEE}{booking_data.get('total_fare', 0):.2f}"],
    ]
    discount = booking_data.get("discount_amount", 0)
    if discount > 0:
        coupon = booking_data.get("coupon_code", "PROMO")
        fare_rows.append([f"Promo Discount ({coupon})", f"- {_RUPEE}{discount:.2f}"])
    fare_rows.append(["Net Amount Paid", f"{_RUPEE}{booking_data.get('final_amount', 0):.2f}"])

    fare_table = Table(fare_rows, colWidths=[190, 110])
    fare_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -2), _FONT_REG),
        ("FONTNAME", (0, -1), (-1, -1), _FONT_BOLD),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, -1), (-1, -1), ORANGE),
        ("TEXTCOLOR", (0, -1), (-1, -1), WHITE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))

    qr_buf = _generate_qr_image(booking_data)
    qr_img = Image(qr_buf, width=32 * mm, height=32 * mm)

    side_table = Table([[fare_table, qr_img]], colWidths=[315, 150])
    side_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "CENTER"),
    ]))
    elements.append(side_table)
    elements.append(Spacer(1, 4 * mm))

    # ── Barcode ─────────────────────────────────────────────────────────────
    try:
        bc_buffer = _generate_barcode_image(booking_data.get("pnr", "0000000000"))
        bc_img = Image(bc_buffer, width=62 * mm, height=16 * mm)
        elements.append(bc_img)
    except Exception:
        elements.append(Paragraph(f"PNR Barcode: {booking_data.get('pnr', '')}", styles["NormalInfo"]))

    elements.append(Spacer(1, 4 * mm))

    # ── Important Information ───────────────────────────────────────────────
    elements.append(Paragraph("Important Instructions & Valid ID Rules", styles["SectionHead"]))
    info_lines = [
        "1. This Electronic Reservation Slip (ERS) is valid only along with an original Government-issued Photo ID during the journey (Aadhaar Card, Voter ID, Passport, PAN Card, Driving License, or Govt. Student ID).",
        "2. Passengers may present either a printed copy or digital ERS on their mobile device during ticket checking.",
        "3. Cancellation charges and IRCTC standard clerkage fee deductions apply as per class rules.",
        f"4. Registered Passenger Contact: {booking_data.get('user_email', '')}  |  Mobile: {booking_data.get('user_mobile', '')}",
        "5. 24x7 Assistance: RailMadad Helpline 139  |  Security / Women Safety: RPF Helpline 182",
    ]
    for line in info_lines:
        elements.append(Paragraph(line, styles["NormalInfo"]))

    elements.append(Spacer(1, 5 * mm))
    elements.append(Paragraph("This is a computer-generated Electronic Reservation Slip. No physical signature is required.", styles["SmallMuted"]))
    elements.append(Paragraph("Indian Railways — RailEase Reservation & Operations System", styles["SmallMuted"]))

    doc.build(elements)
    buffer.seek(0)
    return buffer
