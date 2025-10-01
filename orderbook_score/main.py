import time
from binance_ws import start_socket
from score_generator import generate_score
from signal_engine import get_signal
from score_logger import log_score
from logger import logger

def handle_orderbook_update(orderbook: dict):
    try:
        # Skoru hesapla
        score, metrics = generate_score(orderbook)

        # Sinyali üret
        signal, confidence = get_signal(score)

        # Log kaydı
        log_score(score, signal, confidence, metrics)

        # Terminal çıktısı
        logger.info(f"✅ Score: {score:.2f} | Signal: {signal} (conf={confidence:.2f})")

    except Exception as e:
        logger.error(f"❌ Error in processing orderbook update: {e}")

def main():
    logger.info("🚀 Orderbook Score Engine başlatılıyor...")

    # WebSocket başlat
    start_socket(handle_orderbook_update)

    # Sonsuz döngü
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("🛑 Program manuel olarak durduruldu.")

if __name__ == "__main__":
    main()
