import json
from datetime import datetime
from pathlib import Path
from engine import calculate_final_score

# logs klasörünü oluştur
Path("logs").mkdir(parents=True, exist_ok=True)

LOG_PATH = Path("logs/final_score_log.jsonl")

def append_log(data=None):
    """
    Üretilen skoru zaman damgasıyla birlikte log dosyasına ekler.
    Eğer data None ise engine'den hesaplar.
    """
    if data is None:
        data = calculate_final_score()

    entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "final_score": data["final_score"],
        "components": data["components"]
    }

    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry
