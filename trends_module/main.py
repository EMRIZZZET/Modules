# -*- coding: utf-8 -*-
"""
main.py
Trends24 → (fetch) → (merge & weight) → (LLM BTC-only count) → (score) → (report + history)

Gerekli paketler:
  pip install requests beautifulsoup4 python-dotenv openai
Ortam:
  OPENAI_API_KEY=...
Opsiyonel:
  OPENAI_MODEL, LLM_TEMP, LLM_MAX_TOKENS, LLM_BATCH_SIZE
"""

from __future__ import annotations

import os
import json
import argparse
import datetime
from typing import Dict, Any, List

from dotenv import load_dotenv

# Proje modülleri
from core.utils import utcnow_iso, save_json, read_json
from scrapers.trends24 import fetch_locale
from scrapers.aggregator import merge_and_weight
from core.scorer import compute_score
from core.history import append_and_delta

# Ayarlar (LOCALES yoksa REGIONS'tan türet)
import config.settings as settings
if hasattr(settings, "LOCALES"):
    DEFAULT_LOCALES = list(settings.LOCALES)
else:
    DEFAULT_LOCALES = ["WW" if r == "" else r for r in getattr(settings, "REGIONS", ["WW"])]

DELTA_24H = settings.DELTA_24H
DELTA_7D = settings.DELTA_7D

# -----------------------------
# Yol şablonları (timestamp ile)
# -----------------------------
RAW_PATH_TMPL     = "data/raw/trends_{stamp}.json"
MERGED_PATH_TMPL  = "data/processed/merged_{stamp}.json"
LABELS_PATH_TMPL  = "data/processed/llm_labels_{stamp}.json"
REPORT_PATH       = "reports/trend_score.json"
HISTORY_PATH      = "reports/trend_score_history.json"

# BTC-only ek raporlar
BTC_COUNT_REPORT       = "reports/btc_count.json"
BTC_COUNT_HISTORY_PATH = "reports/btc_count_history.json"
BTC_TREND_SCORE_PATH   = "reports/btc_trend_score.json"


def _banner(text: str) -> None:
    print("\n" + "=" * 8 + f" {text} " + "=" * 8, flush=True)


def run_pipeline(selected_locales: List[str], min_confidence: float, top_n: int) -> Dict[str, Any]:
    """Tüm hattı sırayla çalıştırır ve final raporu döndürür."""
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d_%H%M%S")

    # 1) Fetch - Trends24
    _banner("[1/4] Trends24 çekiliyor")
    per_locale: Dict[str, Any] = {}
    for loc in selected_locales:
        try:
            tags = fetch_locale(loc)
            print(f"  {loc:<16} -> {len(tags)} tag", flush=True)
            per_locale[loc] = tags
        except Exception as e:
            print(f"  {loc:<16} -> HATA: {e}", flush=True)
            per_locale[loc] = []

    raw_out = RAW_PATH_TMPL.format(stamp=stamp)
    save_json(raw_out, {"timestamp_utc": utcnow_iso(), "locales": per_locale})
    print(f"  kaydedildi: {raw_out}", flush=True)

    # 2) Merge & Weight
    _banner("[2/4] Birleştirme & ağırlık")
    merged = merge_and_weight(per_locale)
    merged_out = MERGED_PATH_TMPL.format(stamp=stamp)
    save_json(merged_out, merged)
    print(f"  kaydedildi: {merged_out} (unique tags: {len(merged)})", flush=True)

    # 3) LLM Classify (BTC-ONLY, count-only)
    _banner("[3/4] LLM sınıflandırma (OpenAI — BTC-only)")
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY yok. `.env` dosyasına veya ortam değişkenlerine ekleyin.")
    uniq_tags = sorted(merged.keys())

    from llm.classifier import detect_btc_set, to_labels_map_btc

    det = detect_btc_set(uniq_tags)
    btc_tags = det.get("btc_tags", [])
    default_conf = float(det.get("confidence_mean", 0.75))
    labels = to_labels_map_btc(uniq_tags, btc_tags, default_conf=default_conf)

    # Konsola net sayı ver & mini raporları yaz
    btc_count = len(btc_tags)
    total = len(uniq_tags)
    btc_ratio = (btc_count / total) if total else 0.0
    print(f"  BTC COUNT: {btc_count}/{total}  ({round(100*btc_ratio, 2)}%)", flush=True)

    # Etiket dosyası (scorer için)
    labels_out = LABELS_PATH_TMPL.format(stamp=stamp)
    save_json(labels_out, labels)
    print(f"  kaydedildi: {labels_out}", flush=True)

    # Anlık BTC sayım raporu
    save_json(BTC_COUNT_REPORT, {
        "timestamp_utc": utcnow_iso(),
        "total_hashtags": total,
        "btc_count": btc_count,
        "ratio": round(btc_ratio, 6),
    })
    print(f"  BTC count raporu: {BTC_COUNT_REPORT}", flush=True)

    # BTC sayım history (append)
    hist = read_json(BTC_COUNT_HISTORY_PATH) or []
    hist.append({
        "timestamp_utc": utcnow_iso(),
        "total_hashtags": total,
        "btc_count": btc_count,
        "ratio": round(btc_ratio, 6),
    })
    save_json(BTC_COUNT_HISTORY_PATH, hist)
    print(f"  BTC count history güncellendi: {BTC_COUNT_HISTORY_PATH} (toplam {len(hist)})", flush=True)

    # Geçmişe göre puan (artış/azalış)
    from statistics import mean, pstdev
    import math
    window = 14
    past = hist[:-1][-window:]  # bugünkü hariç son 14
    baseline = mean([x["ratio"] for x in past]) if past else 0.0
    sigma = pstdev([x["ratio"] for x in past]) if len(past) > 1 else 0.0
    eps = max(1e-6, 0.01 * (baseline if baseline > 0 else 1.0))
    z = (btc_ratio - baseline) / (sigma if sigma > 0 else eps)  # z-momentum

    momentum = 50.0 + 40.0 * math.tanh(z)  # ~10–90 bandı
    intensity = 100.0 * btc_ratio          # anlık yoğunluk (0–100)
    btc_trend_score = round(0.6 * intensity + 0.4 * momentum, 2)

    save_json(BTC_TREND_SCORE_PATH, {
        "timestamp_utc": utcnow_iso(),
        "score": btc_trend_score,
        "intensity": round(intensity, 2),
        "momentum": round(momentum, 2),
        "ratio": round(btc_ratio, 6),
        "baseline_ratio": round(baseline, 6),
        "z": round(z, 3),
        "window": window,
        "counts": {"btc": btc_count, "total": total},
    })
    print(f"  BTC trend score: {btc_trend_score}  (intensity={round(intensity,2)}, momentum={round(momentum,2)})", flush=True)
    print(f"  kaydedildi: {BTC_TREND_SCORE_PATH}", flush=True)

    # 4) Score & Report (+history & deltas) — ağırlıklı metrik (BTC=crypto kabul)
    _banner("[4/4] Skor & rapor")
    score, ratio, total_tags, btc_weighted_count, top_btc = compute_score(
        merged, labels, min_confidence=min_confidence, top_n=top_n
    )
    report = {
        "timestamp_utc": utcnow_iso(),
        "trend_score": score,
        "ratio": round(ratio, 4),
        "total_hashtags": total_tags,

        # BTC odaklı alanlar
        "btc_count_all": btc_count,                 # LLM ham sayım
        "btc_count_weighted": btc_weighted_count,   # ağırlıklı (confidence/eşik sonrası)
        "top_btc_hashtags": top_btc,

        # Backward-compat (istersen kaldır)
        "crypto_count_all": btc_count,
        "crypto_count_weighted": btc_weighted_count,
        "top_crypto_hashtags": top_btc,

        "paths": {"raw": raw_out, "merged": merged_out, "labels": labels_out},
        "params": {"min_confidence": min_confidence, "top_n": top_n, "locales": selected_locales, "mode": "btc-only"},
    }
    report = append_and_delta(report, HISTORY_PATH, DELTA_24H, DELTA_7D)
    save_json(REPORT_PATH, report)
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)

    return report


def main() -> None:
    load_dotenv()

    ap = argparse.ArgumentParser(description="Trends24 → LLM BTC-only count → trend_score raporu üretir.")
    ap.add_argument("-l", "--locale", action="append",
                    help="Çekilecek locale (tekrarlanabilir). Ör: -l WW -l turkey")
    ap.add_argument("--all", action="store_true",
                    help="config.settings.LOCALES (yoksa REGIONS) listesinin tamamını kullan")
    ap.add_argument("--min-confidence", type=float, default=0.0,
                    help="Ağırlıklı skorda kullanılacak asgari güven eşiği (default: 0.0)")
    ap.add_argument("--top-n", type=int, default=20,
                    help="Rapor için en ağır BTC hashtag sayısı (default: 20)")
    args = ap.parse_args()

    if args.all:
        selected_locales = list(DEFAULT_LOCALES)
    elif args.locale:
        selected_locales = args.locale
    else:
        selected_locales = list(DEFAULT_LOCALES)

    selected_locales = ["WW" if (x in ("", None)) else x for x in selected_locales]

    try:
        run_pipeline(selected_locales, min_confidence=args.min_confidence, top_n=args.top_n)
    except Exception as e:
        err = {"ok": False, "error": str(e),
               "hint": "Logların yukarısına bak. OPENAI_API_KEY var mı, ağ/erişim hatası var mı kontrol et."}
        print(json.dumps(err, ensure_ascii=False), flush=True)
        raise


if __name__ == "__main__":
    main()
