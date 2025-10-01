# analyzer/score_news.py
# -*- coding: utf-8 -*-
"""
Ham analiz (analyzed.jsonl) -> tek sayılık haber/sentiment skoru.
- 50 = nötr, >50 = pozitif baskın, <50 = negatif baskın
- Kaynak ağırlıkları + zaman bozunumu (exp decay) + hype/fud hafif ceza
- Relative time ("58 minutes ago") desteği, tarih yoksa muhafazakâr varsayım
"""

from __future__ import annotations
import json, math, argparse, re
from pathlib import Path
from datetime import datetime, timezone, timedelta

# ---------- Varsayılan I/O ----------
DEFAULT_IN_FILE = "data/processed/analyzed.jsonl"
DEFAULT_OUT_FILE = "data/processed/news_score_latest.json"

# ---------- Kaynak Ağırlıkları ----------
SOURCE_WEIGHTS = {
    "news": 1.00,
    "analysis": 0.90,
    "technical": 0.60,
    "tv_idea": 0.70,
    "chat": 0.40,
}

# ---------- Zaman Bozulması (saat cinsinden tau) ----------
TAU_HOURS = {
    "news": 72.0,        # 3 gün
    "analysis": 96.0,    # 4 gün
    "technical": 120.0,  # 5 gün
    "tv_idea": 72.0,
    "chat": 24.0,        # 1 gün
}

# Yayın tarihi hiç yoksa kaç saat önce varsayalım (muhafazakâr)
DEFAULT_HOURS_IF_MISSING = 36.0

# ---------- Yardımcılar ----------
def _parse_dt(s):
    """ISO/epoch veya '58 minutes ago'/'1 hour ago' -> UTC aware datetime."""
    if not s:
        return None
    # Epoch (saniye/ms)
    if isinstance(s, (int, float)):
        ts = float(s)
        if ts > 1e12:  # ms
            ts /= 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    try:
        txt = str(s).strip()
        # "Ahmad Muslih58 minutes ago" gibi son kısım relative time ise:
        m = re.search(r'(\d+)\s*(minute|min|hour|hr|hours)\s+ago', txt, re.IGNORECASE)
        if m:
            qty = int(m.group(1))
            unit = m.group(2).lower()
            delta = timedelta(minutes=qty) if unit.startswith("min") else timedelta(hours=qty)
            return datetime.now(timezone.utc) - delta
        # ISO yakınları
        if txt.endswith("Z"):
            txt = txt[:-1] + "+00:00"
        dt = datetime.fromisoformat(txt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None

def _hours_since(dt):
    if not dt:
        return None
    now = datetime.now(timezone.utc)
    return max(0.0, (now - dt).total_seconds() / 3600.0)

def _sign(direction: str) -> int:
    return {"bullish": +1, "bearish": -1}.get((direction or "").lower(), 0)

def _clamp(x, lo, hi):
    return max(lo, min(hi, x))

# ---------- Ana Skorlama ----------
def score(in_file: str, out_file: str):
    pos, neg, n_items = 0.0, 0.0, 0
    src_totals = {}

    p = Path(in_file)
    if not p.exists():
        raise FileNotFoundError(f"Girdi bulunamadı: {in_file}")

    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            x = json.loads(line)
            n_items += 1

            st = (x.get("source_type") or "news").lower()
            w_src = SOURCE_WEIGHTS.get(st, 0.6)

            # zaman ağırlığı
            hours = _hours_since(_parse_dt(x.get("published_at")))
            if hours is None:
                hours = DEFAULT_HOURS_IF_MISSING
            tau = TAU_HOURS.get(st, 72.0)
            w_time = math.exp(- hours / tau)

            # hype/fud hafif ceza
            hype = (x.get("hype") or "neutral").lower()
            hype_pen = 0.9 if hype in ("hype", "fud") else 1.0

            # model çıktıları
            conf = float(x.get("confidence", 0.5))
            impact = float(x.get("impact_score", 50.0)) / 100.0
            sgn = _sign(x.get("direction", "neutral"))

            # katkı
            contrib = impact * conf * w_src * w_time * hype_pen

            # kaynak bazlı toplam
            src_totals.setdefault(st, 0.0)
            src_totals[st] += (contrib if sgn >= 0 else -contrib)

            # pozitif/negatif havuzları
            if sgn >= 0:
                pos += contrib
            else:
                neg += contrib

    # 0..100 ölçeğine getir (50 nötr)
    eps = 1e-9
    raw = (pos - neg) / (pos + neg + eps)
    final = 50.0 + 50.0 * _clamp(raw, -1.0, 1.0)

    out = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "news_score": round(final, 2),
        "by_source": {k: round(v, 4) for k, v in src_totals.items()},
        "meta": {
            "n_items": n_items,
            "weights": {"source": SOURCE_WEIGHTS, "tau_hours": TAU_HOURS},
            "notes": "50 nötr; >50 pozitif baskın; <50 negatif baskın",
        },
    }

    Path(out_file).parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out

# ---------- CLI ----------
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--in",  dest="infile",  default=DEFAULT_IN_FILE,
                    help="Girdi JSONL (analyzer çıktısı)")
    ap.add_argument("--out", dest="outfile", default=DEFAULT_OUT_FILE,
                    help="Çıktı JSON (tek puan)")
    args = ap.parse_args()

    res = score(args.infile, args.outfile)
    print(json.dumps(res, ensure_ascii=False, indent=2))
