# test_ws.py
import websocket
import json
from datetime import datetime

SYMBOL = "btcusdt"
DEPTH = 5
FREQ_MS = 100

STREAM_URL = f"wss://stream.binance.com:9443/ws/{SYMBOL}@depth{DEPTH}@{FREQ_MS}ms"

def on_message(ws, message):
    data = json.loads(message)
    print("\n--- Yeni mesaj ---")
    print(f"Zaman: {datetime.utcnow().isoformat()}")
    print("Anahtarlar:", list(data.keys()))
    print("Bids örnek:", data.get("b", [])[:3])
    print("Asks örnek:", data.get("a", [])[:3])

def on_open(ws):
    print(f"✅ WS bağlandı: {STREAM_URL}")

def on_error(ws, error):
    print(f"⚠️ Hata: {error}")

def on_close(ws, *_):
    print("🔌 Bağlantı kapandı")

if __name__ == "__main__":
    ws = websocket.WebSocketApp(
        STREAM_URL,
        on_message=on_message,
        on_error=on_error,
        on_close=on_close,
        on_open=on_open
    )
    ws.run_forever()
