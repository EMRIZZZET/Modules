# orderbook_score/run.py

import json
from pathlib import Path
from datetime import datetime
from collections import deque

try:
    from .config import SCORE_LOG
except ImportError:
    from config import SCORE_LOG


WINDOW = 150  # ✅ Son kaç satıra bakılsın (ör: 50 tick)


def run():
    """
    En son loglardan skor + sinyal döner.
    Tek satıra değil, son WINDOW kadarına bakar (ortalama alır).
    """
    p = Path(SCORE_LOG)

    if not p.exists():
        return _default_result(reason="SCORE_LOG file not found")

    try:
        # Dosyanın son WINDOW satırını oku (büyük dosyayı yormamak için)
        dq = deque(maxlen=WINDOW)
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    dq.append(line.strip())

        if not dq:
            return _default_result(reason="Empty SCORE_LOG file")

        scores, confs, signals = [], [], []
        last_timestamp, last_metrics = None, {}

        for ln in dq:
            data = json.loads(ln)
            scores.append(float(data.get("score", 50.0)))
            confs.append(float(data.get("confidence", 0.0)))
            signals.append(data.get("signal", "HOLD"))
            last_timestamp = data.get("timestamp", str(datetime.utcnow()))
            last_metrics = data.get("metrics", {})

        avg_score = sum(scores) / len(scores)
        avg_conf = sum(confs) / len(confs)
        majority_signal = max(set(signals), key=signals.count)

        return {
            "module": "orderbook",
            "score": round(avg_score, 2),
            "signal": majority_signal,
            "confidence": round(avg_conf, 2),
            "last_update": last_timestamp,
            "metrics": last_metrics,
            "note": f"Averaged over last {len(dq)} ticks"
        }

    except Exception as e:
        return _default_result(reason=f"Exception: {e}")


def _default_result(reason: str = ""):
    return {
        "module": "orderbook",
        "score": 50.0,
        "signal": "HOLD",
        "confidence": 0.0,
        "last_update": str(datetime.utcnow()),
        "metrics": {},
        "note": reason
    }


if __name__ == "__main__":
    import pprint
    pprint.pprint(run())
