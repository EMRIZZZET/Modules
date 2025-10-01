#config/settings.py
from pathlib import Path
import os

#========= Paths =======
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
LOG_DIR = BASE_DIR / "logs"
REPORT_DIR = PROCESSED_DATA_DIR

for p in (RAW_DATA_DIR, PROCESSED_DATA_DIR, LOG_DIR, REPORT_DIR):
    p.mkdir(parents=True , exist_ok=True)

#=========== Telegram creds (dotenv ile okunacak) =========
API_ID = int(os.getenv("API_ID","0"))
API_HASH = os.getenv("API_HASH","")
SESSION_NAME = os.getenv("SESSION_NAME","btcparser_session")

#sadece dinlemek istediğin grup/channel id lerini buraya koy
ALLOWED_CHAT_IDS = {
    #örnek id ler - kendi gerçek idlerinle değiştir
    1001278195336: "BTCparser1",
    1001394424131: "BTCparser2",
    1001157568377: "BTCparser3",
}

# ======= files =========
EVENTS_JSONL = PROCESSED_DATA_DIR / "events.jsonl"
APP_LOG_FILE = LOG_DIR / "app.log"

# ======== scoring thresholds =====
PARSER1_DORMANT_THRESHOLD_YEARS = 10    # cüzdan oluşturma yaşı >= N yıl ise skorlanır
PARSER1_SCORE_PER_EVENT = 5
PARSER1_SCORE_LIMIT = 35

PARSER2_TX_THRESHOLD = 3500             # blok tx sayısı eşiği
PARSER2_SCORE_PER_BLOCK = 3
PARSER2_SCORE_LIMIT = 20

PARSER3_AMOUNT_THRESHOLD = 1000.0       # toplam (|in| + |out|) BTC eşiği
PARSER3_SCORE_PER_EVENT = 4
PARSER3_SCORE_LIMIT = 25

GLOBAL_CAP = 100
REPORT_EVERY_N_EVENTS = 3               # her N event’te rapor hesapla