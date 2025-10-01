# score_logger.py
import json
from datetime import datetime
from pathlib import Path
import logging
from logging.handlers import RotatingFileHandler
from config import SCORE_LOG
from logger import get_logger

logger = get_logger(__name__)
score_path = Path(SCORE_LOG)
score_path.parent.mkdir(parents=True, exist_ok=True)

# ✅ Rotating log ayarı (max 10MB, 1 yedek dosya)
file_handler = RotatingFileHandler(
    score_path,
    maxBytes=10 * 1024 * 1024,  # 10 MB
    backupCount=1,
    encoding="utf-8"
)

rot_logger = logging.getLogger("score_rotator")
rot_logger.setLevel(logging.INFO)
rot_logger.addHandler(file_handler)


def log_score(score: float, signal: str, confidence: float, metrics: dict):
    """
    Skorları JSON satırları halinde append eder.
    Sadece rotating log kullanılır, latest.json yok.
    """
    entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "score": round(score, 2),
        "signal": signal,
        "confidence": round(confidence, 2),
        "metrics": metrics,
    }

    try:
        # Rotating log’a ekle
        rot_logger.info(json.dumps(entry, ensure_ascii=False))
        logger.debug(f"Score logged: {entry}")

    except Exception as e:
        logger.error(f"Failed to log score: {e}")
