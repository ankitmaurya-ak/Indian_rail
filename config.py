import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _load_dotenv() -> None:
    """Load local .env key-value pairs into os.environ without external deps."""
    env_path = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, val)


_load_dotenv()


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_file = os.path.join(BASE_DIR, ".secret_key")
    if os.path.exists(key_file):
        with open(key_file, "r", encoding="utf-8") as fh:
            val = fh.read().strip()
            if val:
                return val
    generated = secrets.token_hex(32)
    with open(key_file, "w", encoding="utf-8") as fh:
        fh.write(generated)
    return generated


class Config:
    SECRET_KEY = _load_or_create_secret_key()
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "railease.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_TIME_LIMIT = 3600

    # Email (configure with real SMTP for production)
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")

    # UPI Payment
    UPI_ID = os.environ.get("UPI_ID", "railease@upi")
    UPI_PAYEE_NAME = "RailEase Indian Railways"

    # Hybrid Live Indian Railways RapidAPI (irctc-indian-railway-pnr-status)
    RAPIDAPI_KEY = os.environ.get("RAPIDAPI_KEY", "").strip()
    RAPIDAPI_HOST = os.environ.get(
        "RAPIDAPI_HOST", "irctc-indian-railway-pnr-status.p.rapidapi.com"
    ).strip()
    RAPIDAPI_TRAINS_PATH = os.environ.get("RAPIDAPI_TRAINS_PATH", "/between").strip()
    RAPIDAPI_PNR_PATH = os.environ.get("RAPIDAPI_PNR_PATH", "/getPNRStatus").strip()
    RAPIDAPI_TIMEOUT = float(os.environ.get("RAPIDAPI_TIMEOUT", "5"))

    # Optional Google Gemini API for Multi-Turn Chatbot Concierge
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite-preview").strip()
