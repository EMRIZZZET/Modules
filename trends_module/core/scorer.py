# -*- coding: utf-8 -*-
"""
core/scorer.py
Birleşik trend verisi (tag -> weight) ile LLM etiketlerini (is_crypto)
bir araya getirip tek bir "trend_score" üretir.

Formül:
- total_w  = ∑ weight(tag)
- crypto_w = ∑ weight(tag) * 1{is_crypto && confidence >= min_confidence}
- ratio    = crypto_w / total_w
- score    = round(100 * ratio, 2)

Döndürdükleri:
(score_0_100, ratio_0_1, total_unique_tags, crypto_tag_count, top_crypto_list)
top_crypto_list: [{"tag":"#bitcoin","weight":12.34,"locales":18}, ...]
"""

from __future__ import annotations
from typing import Dict, Any, List, Tuple


def _safe_float(x: Any, default: float = 0.0) -> float:
    """Float'a güvenli dönüşüm (NaN/inf ve hatalara karşı)."""
    try:
        v = float(x)
    except Exception:
        return default
    if v != v:  # NaN kontrolü
        return default
    return v


def compute_score(
    merged: Dict[str, Any],
    labels: Dict[str, Dict[str, Any]],
    *,
    min_confidence: float = 0.0,
    top_n: int = 20,
) -> Tuple[float, float, int, int, List[Dict[str, Any]]]:
    """
    :param merged: tag -> {"locales": {...}, "seen_in": int, "best_rank": int, "weight": float}
    :param labels: tag -> {"is_crypto": bool, "confidence": float, "reason": str}
    :param min_confidence: LLM etiketinde asgari güven eşiği (>= bu, True sayılır)
    :param top_n: rapor için döndürülecek en ağır kripto hashtag sayısı
    :return: (score, ratio, total_tags, crypto_tag_count, top_crypto_list)
    """
    merged = merged or {}
    labels = labels or {}

    total_w = 0.0
    crypto_w = 0.0
    total_tags = 0
    crypto_tag_count = 0
    top_items: List[Dict[str, Any]] = []

    for tag, rec in merged.items():
        total_tags += 1

        # Ağırlık
        w = _safe_float(rec.get("weight"), 0.0)
        if w <= 0.0:
            continue
        total_w += w

        # LLM etiketi
        lab = labels.get(tag) or {}
        is_crypto = bool(lab.get("is_crypto", False))
        conf = _safe_float(lab.get("confidence"), 0.0)

        if is_crypto and conf >= min_confidence:
            crypto_tag_count += 1
            crypto_w += w
            top_items.append({
                "tag": tag,
                "weight": round(w, 4),
                "locales": len((rec.get("locales") or {})),
            })

    # Oran ve skor
    ratio = 0.0 if total_w <= 0.0 else (crypto_w / total_w)
    score = round(100.0 * ratio, 2)

    # En ağır kripto tag'leri sırala ve kısalt
    top_items.sort(key=lambda x: x["weight"], reverse=True)
    top_list = top_items[:max(0, int(top_n))]

    return score, ratio, total_tags, crypto_tag_count, top_list
