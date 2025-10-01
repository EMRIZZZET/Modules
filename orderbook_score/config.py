#config.py

import os

# ——— Binance WebSocket Ayarları ———
SYMBOL = os.getenv("SYMBOL", "btcusdt").lower()
DEPTH = int(os.getenv("DEPTH", "5"))              # 5, 10, 20
FREQ_MS = int(os.getenv("FREQ_MS", "1000"))        # 100, 250, 500, 1000

assert DEPTH in (5, 10, 20), "DEPTH must be 5, 10 or 20"
assert FREQ_MS in (100, 250, 500, 1000), "FREQ_MS must be one of 100,250,500,1000"

# ——— Skor Ağırlıkları (Toplam ≈ 1.0) ———
W_IMB = float(os.getenv("W_IMB", "0.35"))          # Orderbook dengesizlik
W_SPR = float(os.getenv("W_SPR", "0.20"))          # Spread sağlığı
W_DPR = float(os.getenv("W_DPR", "0.15"))          # Depth ratio (derinlik oranı)
W_SRG = float(os.getenv("W_SRG", "0.15"))          # Ani değişim/surge
W_TRD = float(os.getenv("W_TRD", "0.15"))          # Kısa trend

# ——— Sinyal Motoru Eşik Değerleri ———
UPPER_ON  = float(os.getenv("UPPER_ON",  "75"))
UPPER_OFF = float(os.getenv("UPPER_OFF", "65"))
LOWER_ON  = float(os.getenv("LOWER_ON",  "25"))
LOWER_OFF = float(os.getenv("LOWER_OFF", "35"))
SMOOTH_ALPHA = float(os.getenv("SMOOTH_ALPHA", "0.2"))  # EMA düzleştirme katsayısı
WINDOW = int(os.getenv("WINDOW", "24"))                # Trend hesaplama penceresi
COOLDOWN_SEC = int(os.getenv("COOLDOWN_SEC", "30"))

# ——— Log Ayarları ———
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_DIR = os.getenv("LOG_DIR", "logs")
SCORE_LOG = os.path.join(LOG_DIR, "orderbook_score_log.jsonl")

# ——— Görsellik ———
LOG_EVERY_N = int(os.getenv("LOG_EVERY_N", "5"))  # Her N ölçümde özet bas
