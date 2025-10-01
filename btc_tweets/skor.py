# skor.py
import os, json, glob, math, argparse, datetime
from statistics import pstdev
from typing import Dict, Any, Iterable, List, Optional

PROCESSED_DIR = os.path.join("data","processed")
SUMMARY_PREFIX = "score_summary_"
HALF_LIFE_HOURS = 48.0  # zaman çürümesi: yarı ömür
NOW = datetime.datetime.now(datetime.timezone.utc)

# Etiket (tag) ağırlıkları – istediğin gibi ayarlayabilirsin
TAG_WEIGHTS: Dict[str, float] = {
    "news": 1.00,
    "macro": 0.95,
    "analysis": 0.85,
    "alpha": 0.85,
    "onchain": 0.85,
    "education": 0.70,
    "meme": 0.35,
    "shill": 0.25,
    "giveaway": 0.20,
    "rumor": 0.40,
}

def _latest_processed(pattern="tweets_mobile_*__scored_*.jsonl") -> Optional[str]:
    files = sorted(glob.glob(os.path.join(PROCESSED_DIR, pattern)))
    return files[-1] if files else None

def _parse_iso(ts: str) -> Optional[datetime.datetime]:
    if not ts:
        return None
    try:
        # "2025-08-12T19:22:48.000Z" → aware UTC
        if ts.endswith("Z"):
            ts = ts[:-1] + "+00:00"
        return datetime.datetime.fromisoformat(ts)
    except Exception:
        return None

def _recency_weight(ts: Optional[str]) -> float:
    dt = _parse_iso(ts)
    if not dt:
        return 0.7  # tarih yoksa orta bir ağırlık ver
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    hours = (NOW - dt).total_seconds() / 3600.0
    if hours < 0:
        hours = 0.0
    # e^(-ln2 * t / half_life)
    return math.exp(-math.log(2.0) * (hours / HALF_LIFE_HOURS))

def _tag_weight(tags: List[str]) -> float:
    if not tags:
        return 0.7
    # listedeki en güçlü etiketi al
    best = 0.0
    for t in tags:
        w = TAG_WEIGHTS.get(str(t).lower().strip(), 0.5)
        if w > best:
            best = w
    return best if best > 0 else 0.5

def _btc_weight(coins: List[str]) -> float:
    if not coins:
        return 0.6
    coins_up = [c.upper() for c in coins]
    return 1.0 if "BTC" in coins_up else 0.6

def _stance_from_score(s: float) -> str:
    if s >= 60:
        return "bullish"
    if s <= 40:
        return "bearish"
    return "neutral"

def read_jsonl(path: str) -> Iterable[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue

def compute_market_score(path: str) -> Dict[str, Any]:
    seen = set()
    contributions = []
    weights = []
    per_influencer: Dict[str, Dict[str, float]] = {}

    n_total = 0
    for row in read_jsonl(path):
        n_total += 1
        permalink = row.get("permalink") or ""
        if permalink and permalink in seen:
            continue
        if permalink:
            seen.add(permalink)

        raw_score = row.get("score", 50)
        conf = float(row.get("confidence", 0.5))
        tags = row.get("tags") or []
        coins = row.get("coins") or []
        ts = row.get("timestamp")

        # merkezle (-1..+1)
        centered = (float(raw_score) - 50.0) / 50.0
        # aşırı uçları yumuşat (tanh)
        centered = math.tanh(centered * 1.5)

        w = max(0.0, min(1.0, conf)) \
            * _tag_weight(tags) \
            * _btc_weight(coins) \
            * _recency_weight(ts)

        # çok düşük ağırlıkları at (gürültü azaltma)
        if w < 0.05:
            continue

        contributions.append(centered * w)
        weights.append(w)

        handle = (row.get("handle") or "").lower()
        if handle:
            agg = per_influencer.setdefault(handle, {"w": 0.0, "c": 0.0})
            agg["w"] += w
            agg["c"] += centered * w

    if not weights:
        # veri yoksa nötr dön
        return {
            "ok": False,
            "reason": "no_effective_data",
            "file": path,
            "score": 50.0,
            "stance": "neutral",
            "details": {},
        }

    w_sum = sum(weights)
    avg_centered = sum(contributions) / w_sum
    # 0..100’e geri ölçekle
    final_score = 50.0 + 50.0 * avg_centered
    final_score = max(0.0, min(100.0, final_score))

    # belirsizlik tahmini (ağırlıklı varyans ~ kabaca)
    # tek tek katkıları normalize etmeden basit bir proxy:
    mean = avg_centered
    var = sum(w * ((c / w - mean) ** 2) for c, w in zip(contributions, weights)) / w_sum
    # standard error
    se = math.sqrt(max(0.0, var)) / math.sqrt(max(1.0, len(weights)))

    # influencer katkıları
    breakdown = []
    for h, v in sorted(per_influencer.items(), key=lambda x: x[1]["w"], reverse=True):
        sub_centered = v["c"] / v["w"] if v["w"] > 0 else 0.0
        breakdown.append({
            "handle": h,
            "weight": round(v["w"], 4),
            "score": round(50.0 + 50.0 * sub_centered, 2),
        })

    return {
        "ok": True,
        "file": path,
        "observations": n_total,
        "used": len(weights),
        "score": round(final_score, 2),
        "stance": _stance_from_score(final_score),
        "uncertainty_se": round(se, 4),
        "half_life_hours": HALF_LIFE_HOURS,
        "now_utc": NOW.isoformat(),
        "influencer_breakdown": breakdown[:12],  # en çok katkı yapan ilk 12
        "weights_sum": round(w_sum, 4),
        "params": {
            "tag_weights": TAG_WEIGHTS,
            "btc_weight_if_missing": 0.6,
            "min_weight_threshold": 0.05,
        }
    }

def main():
    ap = argparse.ArgumentParser(description="processed/*.jsonl → tek pazar skoru")
    ap.add_argument("--file", help="Özel processed JSONL dosyası (varsayılan: en son)")
    args = ap.parse_args()

    in_path = args.file or _latest_processed()
    if not in_path or not os.path.exists(in_path):
        print(json.dumps({"ok": False, "error": "processed dosyası bulunamadı"}))
        return

    res = compute_market_score(in_path)
    print(json.dumps(res, ensure_ascii=False, indent=2))

    # özet dosyasına da yaz
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    stamp = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out_path = os.path.join(PROCESSED_DIR, f"{SUMMARY_PREFIX}{stamp}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(f"saved: {out_path}")

if __name__ == "__main__":
    main()
