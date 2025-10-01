# -*- coding: utf-8 -*-
"""
scrapers/aggregator.py
Birden fazla lokasyondan gelen hashtag listelerini tek bir birleşik yapıda toplar ve
her tag için bir **ağırlık** hesaplar.

Girdi (örnek):
{
  "WW":     ["#bitcoin", "#eth", "#olympics", ...],
  "turkey": ["#bitcoin", "#btcturk", "#eth", ...],
  "japan":  ["#bitcoin", "#xrp", ...]
}

Çıktı (örnek):
{
  "#bitcoin": {
    "locales":   {"WW": 1, "turkey": 1, "japan": 1},   # her lokasyondaki rank (1 tabanlı)
    "seen_in":   3,                                     # kaç lokasyonda göründüğü
    "best_rank": 1,                                     # en iyi (en küçük) rank
    "weight":    12.734                                 # toplam ağırlık
  },
  "#eth":      {...},
  "#olympics": {...}
}

Ağırlık modeli:
- Rank ağırlığı: w_rank = 1 / (rank ** RANK_ALPHA), RANK_ALPHA ~ 0.6
- Kapsama katsayısı: coverage = 1 + ln(1 + k)  (k = tag'in göründüğü lokasyon sayısı)
- Toplam: weight = (∑ w_rank_per_locale) * coverage

Notlar:
- Rank 1 en yüksek öneme sahiptir.
- Aynı lokasyonda tekrar eden tag girişlerine karşı koruma yapılır (locale içinde tekilleştirme).
"""

from __future__ import annotations

import math
from typing import Dict, Any, List, Optional

from config.settings import RANK_ALPHA
from core.utils import normalize_tag


def merge_and_weight(
    per_locale: Dict[str, List[str]],
    rank_alpha: Optional[float] = None
) -> Dict[str, Any]:
    """
    Tüm lokasyonlardan gelen tag listelerini birleştirip ağırlık hesaplar.
    :param per_locale: locale -> sıralı hashtag listesi (rank=1,2,3... sıraya göre)
    :param rank_alpha: opsiyonel, rank üstel katsayısı (default: settings.RANK_ALPHA)
    :return: tag -> {"locales": {loc: rank}, "seen_in": int, "best_rank": int, "weight": float}
    """
    alpha = float(rank_alpha if rank_alpha is not None else RANK_ALPHA)
    out: Dict[str, Any] = {}

    if not per_locale:
        return out

    # 1) Birleştirme: locale bazında rank topla (locale içinde tekrarları ele)
    for loc, tags in per_locale.items():
        if not tags:
            continue

        seen_in_this_loc = set()
        for rank, raw in enumerate(tags, start=1):
            tag = normalize_tag(raw)
            if not tag or tag in seen_in_this_loc:
                continue
            seen_in_this_loc.add(tag)

            rec = out.setdefault(tag, {
                "locales": {},
                "seen_in": 0,
                "best_rank": rank,
                "weight": 0.0,
            })

            # Aynı tag bu loc'da zaten varsa, daha iyi (küçük) rank'ı koru
            prev_rank = rec["locales"].get(loc)
            if prev_rank is None or rank < prev_rank:
                rec["locales"][loc] = rank

            rec["seen_in"] = len(rec["locales"])
            if rank < rec["best_rank"]:
                rec["best_rank"] = rank

    # 2) Ağırlıklandırma: rank ve kapsama etkisi
    for tag, rec in out.items():
        ranks = list(rec["locales"].values())
        if not ranks:
            rec["weight"] = 0.0
            continue

        # Rank ağırlığı toplamı (üst sıralar daha ağır)
        # Örn: rank=1 -> 1/(1**alpha)=1; rank=10 -> 1/(10**alpha)
        w_rank_sum = sum(1.0 / (float(r) ** alpha) for r in ranks)

        # Kapsama: kaç lokasyonda listede olduğuna logaritmik ödül
        k = len(ranks)
        coverage = 1.0 + math.log(1.0 + float(k))

        rec["weight"] = w_rank_sum * coverage

    return out


# İsteğe bağlı: küçük bir self-test (modülü direkt çalıştırırsan)
if __name__ == "__main__":
    sample = {
        "WW":     ["#bitcoin", "#eth", "#olympics"],
        "turkey": ["#bitcoin", "#btcturk", "#eth", "#eth"],  # tekrarı test ediyoruz
        "japan":  ["#bitcoin", "#xrp"],
    }
    merged = merge_and_weight(sample)
    for t, r in sorted(merged.items(), key=lambda kv: kv[1]["weight"], reverse=True):
        print(f"{t:12} seen_in={r['seen_in']:>2} best_rank={r['best_rank']:>2} weight={r['weight']:.4f} ranks={r['locales']}")
