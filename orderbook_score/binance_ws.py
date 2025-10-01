# binance_ws.py (güncel)

import websocket
import threading
import json
import time
from datetime import datetime
from config import SYMBOL, DEPTH, FREQ_MS
from logger import get_logger

logger = get_logger("ws")
on_data_callback = None

STREAM_URL = f"wss://stream.binance.com:9443/ws/{SYMBOL}@depth{DEPTH}@{FREQ_MS}ms"

def handle_message(ws, message):
    global on_data_callback
    try:
        data = json.loads(message)

        # 🔄 normalize: hem "b"/"a" hem de "bids"/"asks" destekle
        bids = data.get("b") or data.get("bids", [])
        asks = data.get("a") or data.get("asks", [])

        # ❗ garanti için liste değilse boş yap
        if not isinstance(bids, list):
            bids = []
        if not isinstance(asks, list):
            asks = []

        # 🕒 timestamp ekle
        orderbook = {
            "timestamp": datetime.utcnow().isoformat(),
            "b": bids,
            "a": asks
        }

        logger.debug(f"📥 WS orderbook: {len(bids)} bids / {len(asks)} asks")

        if on_data_callback:
            on_data_callback(orderbook)

    except Exception as e:
        logger.error(f"Error parsing WS message: {e}")

def on_error(ws, error):
    logger.error(f"WebSocket error: {error}")

def on_close(ws, close_status_code, close_msg):
    logger.warning("WebSocket closed, reconnecting in 5s...")
    time.sleep(5)
    start_ws()

def on_open(ws):
    logger.info(f"WS connected: {SYMBOL.upper()} depth={DEPTH} freq={FREQ_MS}ms")

def start_ws():
    ws = websocket.WebSocketApp(
        STREAM_URL,
        on_message=handle_message,
        on_error=on_error,
        on_close=on_close,
        on_open=on_open
    )
    t = threading.Thread(target=ws.run_forever, daemon=True)
    t.start()

def start_socket(callback):
    global on_data_callback
    on_data_callback = callback
    start_ws()
