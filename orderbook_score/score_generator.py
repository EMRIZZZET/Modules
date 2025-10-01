#score_generator.py
from typing import Dict, Tuple
from config import W_IMB, W_SPR, W_DPR, W_SRG, W_TRD
from dominance_calculator import calculate_dominance


def composite_score(metrics: Dict[str, float]) -> float:
    imb = float(metrics.get("imbalance", 0.5))         # 0..1
    spr = float(metrics.get("spread", 0.5))            # 0..1, küçük daha iyi
    dpr = float(metrics.get("depth_ratio", 1.0))       # 0..inf, dengeli ise ≈ 1
    srg = float(metrics.get("surge_score", 0.0))       # 0..1
    trd = float(metrics.get("trend_score", 0.5))       # 0..1

    spread_health = max(0.0, 1.0 - min(spr, 1.0))       # spread küçükse iyidir
    depth_health = min(dpr, 2.0) / 2.0                  # 0..1 arası normalize

    score = 100.0 * (
        W_IMB * imb +
        W_SPR * spread_health +
        W_DPR * depth_health +
        W_SRG * srg +
        W_TRD * trd
    )

    return round(max(0.0, min(100.0, score)), 2)


def generate_score(orderbook: Dict) -> Tuple[float, Dict[str, float]]:
    """
    Ham orderbook datasından metrikleri çıkar ve toplam puanı üret.
    Binance 'b' (bids) ve 'a' (asks) string olarak gönderiyor, float'a çevirdik.
    """
    bids_raw = orderbook.get("b", [])  # [["price", "qty"], ...]
    asks_raw = orderbook.get("a", [])

    # String -> float dönüşümü
    bids = [(float(p), float(q)) for p, q in bids_raw if float(q) > 0]
    asks = [(float(p), float(q)) for p, q in asks_raw if float(q) > 0]

    if not bids or not asks:
        raise ValueError("Empty bids or asks")

    metrics = {
        "imbalance": calculate_dominance(bids, asks),
        "spread": asks[0][0] - bids[0][0],
        "depth_ratio": sum(q for _, q in bids) / max(1e-6, sum(q for _, q in asks)),
        "surge_score": 0.0,  # placeholder
        "trend_score": 0.5   # placeholder
    }

    score = composite_score(metrics)
    return score, metrics
