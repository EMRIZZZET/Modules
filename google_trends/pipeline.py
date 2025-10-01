"""
Boru hattı (orchestrator):
- keywords listesi verilir
- fetcher ile RAW veriyi çeker
- scorer ile analiz/normalize/score üretir
- analyzed ve summary report dosyalarını versiyonlu + latest olarak yazar
- healthcheck dosyasını günceller
"""
import json
from pathlib import Path

from config.settings import RAW_DIR, PROC_DIR, REPORT_DIR, LATEST_ANALYZED, LATEST_REPORT, HEALTH_DIR
from fetcher import fetch_trends
from scorer import analyze_and_score_file
from storage import write_versioned
from utils.logger import info

def run_pipeline(keywords: list, geo: str):
    # 1) Veri çek
    raw_path = fetch_trends(keywords, geo=geo)

    # 2) Analiz + skor (geçici output'a yaz, sonra versiyonluya aktar)
    analyzed_tmp = PROC_DIR / "analyzed_tmp.json"
    analyzed_path = analyze_and_score_file(raw_path, analyzed_tmp)

    analyzed = json.loads(analyzed_path.read_text(encoding="utf-8"))

    # 3) Report (özet + sadece skorlar)
    scores = {k: v["score"] for k, v in analyzed["scores"].items()}
    top5 = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:5]

    report = {
        "timestamp": analyzed["timestamp"],
        "geo": analyzed["geo"],
        "summary": {
            "count": len(scores),
            "top5": top5
        },
        "scores": scores
    }

    # 4) Versiyonlu + latest yaz
    analyzed_v = write_versioned(PROC_DIR,   "analyzed_trends", analyzed, LATEST_ANALYZED)
    report_v   = write_versioned(REPORT_DIR, "trend_score",     report,   LATEST_REPORT)

    # 5) Healthcheck güncelle
    (HEALTH_DIR / "last_ok.txt").write_text(analyzed["timestamp"])

    info("pipeline.ok", analyzed=str(analyzed_v), report=str(report_v))
    return analyzed_v, report_v
