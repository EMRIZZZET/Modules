#logger.py
import os
import logging
from logging.handlers import TimedRotatingFileHandler
from config import LOG_DIR,LOG_LEVEL


os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "orderbook.log")

def get_logger(name="orderbook") -> logging.Logger:
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger  # aynı logger tekrar ayarlanmasın

    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    # ——— Dosyaya log yazan handler
    file_handler = TimedRotatingFileHandler(
        LOG_FILE, when="midnight", backupCount=7, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    # ——— Terminale log yazan handler
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

    return logger

# modül içinden import ettiğimizde direkt logger hazır olsun
logger = get_logger()