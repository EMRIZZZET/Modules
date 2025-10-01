import json
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict,Any

from config.settings import REPORT_DIR
from .score_calculator import calculate_flow_score

def _recommendation(score: float) -> str:
    if score >= 80:
        return "🔥 Very High Activity — watch closely"
    if score >= 60:
        return "⚠️ High Activity — elevated risk/opportunity"
    if score >= 40:
        return "↔️ Moderate Activity"
    if score >= 20:
        return "🟢 Low Activity"
    return "🟢 Very Low Activity"

def write_reports() -> Dict[str,Any]:
    """
    flow_scoru hesaplar json ve markdown raporlarını data/processed içine yazar ve payloadı döndürür.
    """

    ts = datetime.now(tz=timezone.utc).isoformat()
    res = calculate_flow_score()

    payload: Dict[str,Any] = {
        "timestamp" : ts,
        "flow_score":res["flow_score"],
        "by_parser" :res["by_parser"],
        "events_considered" : res["events_considered"],
        "recommendation": _recommendation(res["flow_score"]),
    }

    REPORT_DIR.mkdir(parents=True , exist_ok=True)

    #json rapor
    (REPORT_DIR / "flow_score_report.json").write_text(
        json.dumps(payload,indent=2,ensure_ascii=False),encoding="utf-8"
    )

    #markdown rapor
    md = (
        f"# BTC Wallet Flow Score\n"
        f"- **Timestamp (UTC):** {ts}\n"
        f"- **Score:** {res['flow_score']}\n"
        f"- **Breakdown:** {res['by_parser']}\n"
        f"- **Events considered:** {res['events_considered']}\n"
        f"- **Recommendation:** {_recommendation(res['flow_score'])}\n"
    )
    (REPORT_DIR / "flow_score_report.md").write_text(md,encoding="utf-8")

    return payload