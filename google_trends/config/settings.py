"""
Tüm ayarların merkezi. Buradan tek noktadan yönetirsin.
"""

from pathlib import Path

# Google Trends konum/bölge: "" = Global, "TR" = Türkiye, "US" = Amerika vb.
GEO = "TR"

# Zaman penceresi: pytrends formatı
# Örn: "today 3-m" (son 90 gün), "today 12-m" (son 12 ay)
TIMEFRAME = "today 3-m"

# Pytrends aynı payload'da çok kelimeyi sevmez; güvenli batch boyutu
BATCH_SIZE = 4

# Batch'ler arası bekleme (saniye) - nazik davranalım
SLEEP_BETWEEN_BATCH = 1.2

# Yol ayarları
ROOT = Path(__file__).resolve().parents[1]  # modules/google_trends
DATA_DIR   = ROOT / "data"
RAW_DIR    = DATA_DIR / "raw"
PROC_DIR   = DATA_DIR / "processed"
REPORT_DIR = DATA_DIR / "reports"
HEALTH_DIR = ROOT / "health"

# Klasörleri garantiye al
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROC_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)
HEALTH_DIR.mkdir(parents=True, exist_ok=True)

# Skor ağırlıkları (toplam 1.0)
WEIGHTS = {
    "growth":         0.35,  # büyüme (son 7 gün ort - önceki 7 gün ort)
    "momentum":       0.30,  # son 14 gün trend eğimi
    "peak_proximity": 0.20,  # tepeye yakınlık (son değer / max)
    "stability":      0.15,  # oynaklığın tersi (daha sakin = daha yüksek)
}

# Kolay erişim için "son kopya" dosya yolları (her koşuda güncellenir)
LATEST_ANALYZED = PROC_DIR / "analyzed_trends_latest.json"
LATEST_REPORT   = REPORT_DIR / "trend_score_latest.json"

# Eşzamanlı çalışmayı önleyen kilit dosyası
LOCK_FILE = ROOT / ".run.lock"
