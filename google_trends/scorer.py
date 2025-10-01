"""
Skorlayıcı:
- Her kelime için ham metrikleri hesaplar:
  * growth: son 7 gün ort - önceki 7 gün ort
  * momentum: son 14 gün lineer regresyon eğimi (gün/gün artış trendi)
  * peak_proximity: son değerin kendi tarihsel max'ına yakınlığı (%)
  * stability_raw: oynaklığın tersi için önce "negatif varyans" kullanırız (yüksek iyi olsun diye)

- Daha sonra "tüm kelimeler üzerinde" metrikleri 0–100 aralığına min-max ile normalize eder.
  Böylece karşılaştırılabilir olur (tek kelimeye göre normalizasyon anlamsız olurdu).

- Ağırlıkları `config.settings.WEIGHTS` ile toplayıp 0–100 final score üretir.
"""
import json
import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple

from config.settings import WEIGHTS
from utils.logger import info

# --- Yardımcılar ---

def _safe_minmax(values: List[float]) -> Tuple[float, float]:
    """Dizi tekil ya da sabit ise hi-lo = 0 durumunu yönet."""
    arr = np.array(values, dtype=float)
    vmin, vmax = float(np.min(arr)), float(np.max(arr))
    if vmax - vmin == 0:
        # hepsi aynıysa min=0, max=1 diyerek tüm değerleri 0 yapacağız (normalize sonucu)
        return 0.0, 1.0
    return vmin, vmax

def _minmax_norm_scalar(x: float, vmin: float, vmax: float) -> float:
    """Tek bir sayıyı verilen min-max'a göre 0–100'e çevir."""
    if vmax - vmin == 0:
        return 0.0
    return (x - vmin) / (vmax - vmin) * 100.0

# --- Ham metrikler ---

def compute_raw_metrics(values: List[int]) -> Dict[str, float]:
    """
    values: 0–100 arası Google Trends yoğunluk değerleri (günlük)
    dönen: ham metrikler (normalize edilmemiş)
    """
    v = np.array(values, dtype=float)

    # Yeterince veri yoksa dolgu (edge pad) - metrikler çökmeyecek
    if v.size < 14:
        v = np.pad(v, (14 - v.size, 0), mode="edge")

    # Growth: son 7 gün ort - önceki 7 gün ort
    win = 7
    recent = float(np.mean(v[-win:]))
    prev   = float(np.mean(v[-2*win:-win])) if v.size >= 2*win else float(np.mean(v[:-win]))
    growth = recent - prev  # tipik aralık -100..+100

    # Momentum: son 14 güne lineer fit (eğim)
    y = v[-14:]
    x = np.arange(y.size)
    slope = float(np.polyfit(x, y, 1)[0]) if y.size >= 2 else 0.0

    # Peak proximity: son değer max'a ne kadar yakın (%)
    vmax = float(np.max(v)) if v.size else 0.0
    last = float(v[-1]) if v.size else 0.0
    peak_prox = 0.0 if vmax == 0.0 else (last / vmax) * 100.0  # zaten % cinsinden

    # Stability: düşük varyans = iyi. Normalize kolay olsun diye negatif varyans
    last30 = v[-30:] if v.size >= 30 else v
    var = float(np.var(last30)) if last30.size > 1 else 0.0
    stability_raw = -var  # daha yüksek iyi olsun diye eksi işareti

    return {
        "growth": growth,
        "momentum": slope,
        "peak_proximity": peak_prox,
        "stability_raw": stability_raw
    }

def normalize_metrics_across_keywords(metrics_by_kw: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, float]]:
    """
    Tüm kelimeler üzerinden metrikleri 0–100'e normalize eder.
    - growth, momentum, peak_proximity, stability_raw (negatif varyans)
    stability_raw -> normalize edildikten sonra "stability" adıyla döndürür.
    """
    # Her metric için listeler topla
    growths = [m["growth"] for m in metrics_by_kw.values()]
    momenta = [m["momentum"] for m in metrics_by_kw.values()]
    peaks   = [m["peak_proximity"] for m in metrics_by_kw.values()]
    stabs   = [m["stability_raw"] for m in metrics_by_kw.values()]

    gmin, gmax = _safe_minmax(growths)
    mmin, mmax = _safe_minmax(momenta)
    pmin, pmax = _safe_minmax(peaks)
    smin, smax = _safe_minmax(stabs)

    out = {}
    for kw, m in metrics_by_kw.items():
        out[kw] = {
            "growth":         _minmax_norm_scalar(m["growth"], gmin, gmax),
            "momentum":       _minmax_norm_scalar(m["momentum"], mmin, mmax),
            "peak_proximity": _minmax_norm_scalar(m["peak_proximity"], pmin, pmax),
            # stability_raw -> stability (0–100, yüksek iyi)
            "stability":      _minmax_norm_scalar(m["stability_raw"], smin, smax),
        }
    return out

def aggregate_score(metrics: Dict[str, float], weights: Dict[str, float] = None) -> float:
    """
    Normalize edilmiş metrikleri (0–100) ağırlıklarla birleştirir.
    """
    w = weights or WEIGHTS
    s = (metrics["growth"] * w["growth"] +
         metrics["momentum"] * w["momentum"] +
         metrics["peak_proximity"] * w["peak_proximity"] +
         metrics["stability"] * w["stability"])
    # 0–100 aralığına kırp
    return float(np.clip(s, 0.0, 100.0))

# --- Dosya tabanlı analiz/rapor ---

def analyze_and_score_file(raw_json_path: Path, analyzed_out: Path) -> Path:
    """
    RAW JSON'ı okur -> metrikleri hesaplar -> tüm kelimeler üzerinde normalize eder
    -> skorları toplayıp "analyzed" JSON olarak yazar.
    """
    raw = json.loads(raw_json_path.read_text(encoding="utf-8"))
    data = raw["data"]

    # 1) Tüm kelimeler için ham metrikleri hesapla
    metrics_by_kw_raw = {}
    for kw, serie in data.items():
        values = [r["value"] for r in serie]
        metrics_by_kw_raw[kw] = compute_raw_metrics(values)

    # 2) Tüm kelimeler üzerinden normalize et
    metrics_by_kw_norm = normalize_metrics_across_keywords(metrics_by_kw_raw)

    # 3) Skorları topla
    analyzed = {
        "timestamp": raw["timestamp"],
        "geo": raw["geo"],
        "timeframe": raw["timeframe"],
        "scores": {}
    }
    for kw, nm in metrics_by_kw_norm.items():
        score = aggregate_score(nm)
        analyzed["scores"][kw] = {
            "metrics": nm,                 # 0–100 normalize metrikler
            "score": score,                # 0–100 final skor
            "last_value": data[kw][-1]["value"] if data.get(kw) else None
        }

    analyzed_out.write_text(json.dumps(analyzed, ensure_ascii=False, indent=2))
    info("analyze.done", out=str(analyzed_out))
    return analyzed_out
