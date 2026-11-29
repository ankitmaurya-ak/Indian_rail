"""
Dynamic UPI QR Code Generator.

Generates UPI-compliant QR codes for payment screens.
Compatible with Google Pay, PhonePe, Paytm, BHIM, Cred.

UPI URI format:
  upi://pay?pa=<VPA>&pn=<Name>&am=<Amount>&cu=INR&tn=<Note>
"""

import io
import base64
import qrcode


def generate_upi_qr(
    upi_id: str,
    payee_name: str,
    amount: float,
    transaction_note: str = "RailEase Ticket Payment",
) -> str:
    """
    Generate a UPI QR code and return it as a base64-encoded PNG data URI.

    Args:
        upi_id: UPI VPA (e.g., railease@upi)
        payee_name: Name of the payee
        amount: Payment amount in INR
        transaction_note: Note for the transaction

    Returns:
        Base64 data URI string for embedding in <img> tags.
    """
    upi_uri = (
        f"upi://pay?"
        f"pa={upi_id}"
        f"&pn={payee_name.replace(' ', '%20')}"
        f"&am={amount:.2f}"
        f"&cu=INR"
        f"&tn={transaction_note.replace(' ', '%20')}"
    )

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(upi_uri)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#1a237e", back_color="white")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return f"data:image/png;base64,{b64}"


def generate_pnr_qr(pnr: str) -> str:
    """Generate a QR code for a PNR number (for tickets)."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=3,
    )
    qr.add_data(f"IRCTC-PNR:{pnr}")
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return f"data:image/png;base64,{b64}"
