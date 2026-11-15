import os
from datetime import timezone, timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

def load_dotenv(dotenv_path=None, override=False):
    """Load key-value environment variables from .env file into os.environ."""
    if dotenv_path is None:
        dotenv_path = os.path.join(BASE_DIR, '.env')
    if os.path.exists(dotenv_path):
        try:
            with open(dotenv_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    k, v = line.split('=', 1)
                    k = k.strip()
                    v = v.strip().strip("'\"")
                    # Set if override requested (and value is non-empty), or if not yet in os.environ, or if existing os.environ value is empty
                    if k:
                        if (override and v) or (k not in os.environ) or (not os.environ.get(k) and v):
                            os.environ[k] = v
        except Exception:
            pass

# Load .env file at configuration initialization
load_dotenv()

DATABASE_PATH = os.path.join(BASE_DIR, 'mediconnect.db')
SECRET_KEY = os.environ.get('SECRET_KEY', 'mediconnect-secret-key-cse-2026')

# Indian Standard Time (IST) is UTC+5:30
IST = timezone(timedelta(hours=5, minutes=30))

# Slot configuration: 9:00 AM to 5:00 PM (each slot 30 mins)
SLOT_START_HOUR = 9
SLOT_END_HOUR = 17
SLOT_DURATION_MINUTES = 30
BOOKING_WINDOW_DAYS = 14
CANCELLATION_CUTOFF_HOURS = 2

# Standard daily time slots
DAILY_TIME_SLOTS = [
    "09:00", "09:30", "10:00", "10:30",
    "11:00", "11:30", "12:00", "12:30",
    "13:00", "13:30", "14:00", "14:30",
    "15:00", "15:30", "16:00", "16:30"
]

# Supported Multilingual Options
SUPPORTED_LANGUAGES = ['en', 'kn', 'hi', 'te', 'ta', 'ml']
DEFAULT_LANGUAGE = 'en'

# Gmail SMTP Configuration from .env
EMAIL_HOST = os.environ.get('EMAIL_HOST') or os.environ.get('SMTP_HOST', 'smtp.gmail.com')
try:
    EMAIL_PORT = int(os.environ.get('EMAIL_PORT') or os.environ.get('SMTP_PORT', 587))
except (ValueError, TypeError):
    EMAIL_PORT = 587

EMAIL_USER = os.environ.get('EMAIL_USER') or os.environ.get('GMAIL_ADDRESS') or os.environ.get('GMAIL_USER', '')
raw_pass = os.environ.get('EMAIL_PASS') or os.environ.get('GMAIL_APP_PASSWORD') or os.environ.get('GMAIL_PASSWORD', '')
EMAIL_PASS = raw_pass.replace(' ', '').strip() if raw_pass else ''
EMAIL_FROM = os.environ.get('EMAIL_FROM') or EMAIL_USER

# Backward compatibility aliases
SMTP_HOST = EMAIL_HOST
SMTP_PORT = EMAIL_PORT
GMAIL_ADDRESS = EMAIL_USER
GMAIL_APP_PASSWORD = EMAIL_PASS
