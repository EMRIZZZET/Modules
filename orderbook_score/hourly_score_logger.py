#hourly_score_logger.py
import json
from datetime import datetime
from pathlib import Path
from statistics import mean, stdev
from config import SCORE_LOG
from logger import get_logger

logger = get_logger(__name__)
HOURLY_LOG = Path(SCORE_LOG).parent / "orderbook_hourly.jsonl"

def log_hourly_summary():
    try:
        with open(SCORE_LOG, "r", encoding="utf-8") as f:
            lines = [json.loads(ln) for ln in f if ln.strip()]
    except Exception as e:
        logger.error(f"Failed to read SCORE_LOG: {e}")
        return

    # Geçerli saate ait olan skorları filtrele
    now = datetime.utcnow()
    current_hour = now.replace(minute=0, second=0, microsecond=0)

    hourly_data = [ln for ln in lines if datetime.fromisoformat(ln["timestamp"]).replace(minute=0, second=0, microsecond=0) == current_hour]

    if not hourly_data:
        logger.warning("No data to summarize for this hour.")
        return

    scores = [entry["score"] for entry in hourly_data]
    signals = [entry["signal"] for entry in hourly_data]

    summary = {
        "hour": current_hour.isoformat(),
        "score_avg": round(mean(scores), 2),
        "score_std": round(stdev(scores), 2) if len(scores) > 1 else 0,
        "buy_count": signals.count("BUY"),
        "sell_count": signals.count("SELL"),
        "hold_count": signals.count("HOLD"),
        "total_entries": len(scores)
    }

    try:
        with open(HOURLY_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(summary) + "\n")
        logger.info(f"📈 Hourly summary logged: {summary}")
    except Exception as e:
        logger.error(f"Failed to write hourly summary: {e}")
