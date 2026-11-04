"""Environment-driven configuration. No secrets are stored here."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    """Minimal .env loader so the CLI pipeline sees the same keys as Streamlit."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

DATA_DIR = ROOT / "data"
BRONZE_DIR = DATA_DIR / "bronze"
DB_PATH = Path(os.getenv("NUSAPULSE_DB") or DATA_DIR / "nusapulse.duckdb")

# FR-02 validation ranges
PRICE_MIN = 1_000
PRICE_MAX = 500_000
RAIN_MAX = 500
TEMP_MIN = 10
TEMP_MAX = 45

# FR-03 anomaly thresholds
Z_THRESHOLD = 2.5
WOW_THRESHOLD = 15.0

# FR-04 lead-time lags (days)
LAGS = (3, 7, 14, 21)

# NFR: cap paid LLM calls per pipeline run
MAX_AI_CALLS = 10

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

BMKG_URL = "https://api.bmkg.go.id/publik/prakiraan-cuaca"
BAPANAS_URL = "https://api-panelhargav2.badanpangan.go.id/api/front/harga-pangan-table-v2"
NEWS_RSS_URL = "https://news.google.com/rss/search"
