"""
Basit bir duman testi: metrik/score üretimi çökmüyor mu?
pytest ile çalıştırabilirsin.
"""
from scorer import compute_raw_metrics, normalize_metrics_across_keywords, aggregate_score

def test_score_pipeline_minimal():
    # 2 kelimeye sahte veriler
    raw = {
        "kw1": {"values": list(range(10, 60))},         # yükselen trend
        "kw2": {"values": [50] * 50}                    # sabit trend
    }
    metrics_raw = {k: compute_raw_metrics(v["values"]) for k,v in raw.items()}
    metrics_norm = normalize_metrics_across_keywords(metrics_raw)
    for k, m in metrics_norm.items():
        s = aggregate_score(m)
        assert 0.0 <= s <= 100.0
