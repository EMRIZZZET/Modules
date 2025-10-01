import os
from dotenv import load_dotenv
load_dotenv()

# Ağ ayarları
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "20"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "5"))
BACKOFF_BASE = float(os.getenv("BACKOFF_BASE", "1.5"))  # üstel geri çekilme tabanı
JITTER_MAX = float(os.getenv("JITTER_MAX", "0.5"))

# Proxy (opsiyonel)
HTTP_PROXY = os.getenv("HTTP_PROXY")       # ör: http://user:pass@host:port
HTTPS_PROXY = os.getenv("HTTPS_PROXY")
ALL_PROXY = os.getenv("ALL_PROXY")         # socks5://host:port gibi

# UA rotasyonu
USER_AGENTS = [
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
  "(KHTML, like Gecko) Chrome/119.0 Safari/537.36",
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
  "(KHTML, like Gecko) Version/17.2 Safari/605.1.15",
  "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
]

# Depolama
DATA_DIR = os.getenv("DATA_DIR", "/opt/bitcator/_bsk/data")
os.makedirs(DATA_DIR, exist_ok=True)
SQLITE_PATH = os.path.join(DATA_DIR, "cache.sqlite3")
JSONL_PATH  = os.path.join(DATA_DIR, "items.jsonl")

# Nezaket (polite) ayarları
MIN_DELAY = float(os.getenv("MIN_DELAY", "0.5"))
MAX_DELAY = float(os.getenv("MAX_DELAY", "1.5"))
