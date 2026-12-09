"""All settings come from environment variables (or a local .env file)."""
import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip() or "sqlite:///./dashboard.db"
    # Neon / Supabase give "postgres://" or "postgresql://"; SQLAlchemy needs the driver name.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = _database_url()
APP_PASSWORD = os.getenv("APP_PASSWORD", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")
COOKIE_SECURE = _bool("COOKIE_SECURE")
TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "Africa/Casablanca"))

VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:you@example.com")

# Chat page. Get a key at https://aistudio.google.com/apikey
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.8-flash"
# How long the model reasons before answering: low (fast), medium, high, or "default".
GEMINI_THINKING = os.getenv("GEMINI_THINKING", "").strip().lower() or "low"

SCHEDULER_ENABLED = _bool("SCHEDULER_ENABLED", "true")
SCHEDULER_INTERVAL = int(os.getenv("SCHEDULER_INTERVAL", "30"))
CRON_SECRET = os.getenv("CRON_SECRET", "")
# Hour (0-23, local time) of the daily "what you have to do" notification. Empty = off.
DIGEST_HOUR = int(os.getenv("DIGEST_HOUR")) if os.getenv("DIGEST_HOUR", "").strip() else None


def check() -> None:
    """Refuse to start without the secrets that protect your data."""
    if len(APP_PASSWORD) < 8:
        raise RuntimeError("Set APP_PASSWORD (at least 8 characters) in .env")
    if len(SECRET_KEY) < 32:
        raise RuntimeError("Set SECRET_KEY (at least 32 characters) in .env. "
                           "Run: python scripts/setup_env.py")
