# scoring/score_calculator.py
from __future__ import annotations

import json
from pathlib import Path
from datetime import date
from typing import Dict, Any, List

from config.settings import (
    EVENTS_JSONL,
    PARSER1_DORMANT_THRESHOLD_YEARS,
    PARSER1_SCORE_PER_EVENT,
    PARSER1_SCORE_LIMIT,
    PARSER2_TX_THRESHOLD,
    PARSER2_SCORE_PER_BLOCK,
    PARSER2_SCORE_LIMIT,
    PARSER3_AMOUNT_THRESHOLD,
    PARSER3_SCORE_PER_EVENT,
    PARSER3_SCORE_LIMIT,
    GLOBAL_CAP,
)
from utils.helpers import read_text_lines


def _load_events(path: Path = EVENTS_JSONL, max_lines: int = 500) -> List[Dict[str, Any]]:
    """
    events.jsonl dosyasının son max_lines satırını JSON olarak döndür.
    Dosya yoksa boş liste döner.
    """
    lines = read_text_lines(path)
    lines = lines[-max_lines:] if max_lines and len(lines) > max_lines else lines

    out: List[Dict[str, Any]] = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return out


def _years_since(yyyy_mm_dd: str) -> float:
    """'YYYY-MM-DD' -> bugüne kadar kaç yıl geçmiş (float)"""
    try:
        y, m, d = [int(x) for x in yyyy_mm_dd.split("-")]
        dt = date(y, m, d)
        return (date.today() - dt).days / 365.25
    except Exception:
        return 0.0


def score_from_events() -> Dict[str, Any]:
    """
    Son ~500 olayı değerlendirerek parser bazlı skor ve toplam flow_score hesaplar.
    
    Kurallar:
      - parser1 (dormant_wakeup): created >= N yıl ise event başına +P puan
      - parser2:
          * block_activity: tx_count >= eşik ise +Q puan
          * wallet_activity: |in|+|out| >= 1000 BTC ise +bonus
      - parser3:
          * wallet_activity: |in|+|out| >= eşik ise +R puan
          * in/out sayısı >= 100 ise ekstra +bonus
    """
    events = _load_events()
    s1 = s2 = s3 = 0.0

    for ev in events:
        src = ev.get("source")
        evt = ev.get("event")

        # ---- Parser1 ----
        if src == "BTCparser1" and evt == "dormant_wakeup":
            created = ev.get("created_date")
            if created and _years_since(created) >= PARSER1_DORMANT_THRESHOLD_YEARS:
                s1 += PARSER1_SCORE_PER_EVENT

        # ---- Parser2 ----
        elif src == "BTCparser2":
            if evt == "block_activity":
                tx = int(ev.get("tx_count") or 0)
                if tx >= PARSER2_TX_THRESHOLD:
                    s2 += PARSER2_SCORE_PER_BLOCK

            elif evt == "wallet_activity":
                # büyük balina transferleri
                total_abs = 0.0
                if ev.get("amount_in"):
                    total_abs += float(ev["amount_in"])
                if ev.get("amount_out"):
                    total_abs += abs(float(ev["amount_out"]))
                if total_abs >= 1000:  # sabit bonus eşiği
                    s2 += 2  # bonus puan

        # ---- Parser3 ----
        elif src == "BTCparser3" and evt == "wallet_activity":
            total_abs = 0.0
            if ev.get("amount_in"):
                total_abs += float(ev["amount_in"])
            if ev.get("amount_out"):
                total_abs += abs(float(ev["amount_out"]))
            if total_abs >= PARSER3_AMOUNT_THRESHOLD:
                s3 += PARSER3_SCORE_PER_EVENT

            # ekstra: in/out satırı varsa bonus
            raw = ev.get("raw") or ""
            if "in/out:" in raw:
                try:
                    # örn. "in/out: 162/571"
                    part = raw.split("in/out:")[-1].strip()
                    ins, outs = part.split("/")
                    ins, outs = int(ins), int(outs)
                    if ins >= 100 or outs >= 100:
                        s3 += 2  # bonus puan
                except Exception:
                    pass

    # parser bazlı tavanlar
    s1 = min(s1, PARSER1_SCORE_LIMIT)
    s2 = min(s2, PARSER2_SCORE_LIMIT)
    s3 = min(s3, PARSER3_SCORE_LIMIT)

    total = min(GLOBAL_CAP, s1 + s2 + s3)

    return {
        "by_parser": {
            "parser1": s1,
            "parser2": s2,
            "parser3": s3,
        },
        "flow_score": total,
        "events_considered": len(events),
    }


def calculate_flow_score() -> Dict[str, Any]:
    """ Dışarıya açık ana API: flow_score sözlüğünü döndürür. """
    return score_from_events()
