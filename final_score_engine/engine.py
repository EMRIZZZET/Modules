import json
from datetime import datetime
from pathlib import Path
from weight_config import MODULE_WEIGHTS

def load_json_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[{path}] ❌ Error: {e}")
        return None

def calculate_final_score():
    components = []
    total_weight = sum(MODULE_WEIGHTS.values())
    weighted_sum = 0

    # ✅ btc_tweets
    data = load_json_file("../btc_tweets/data/processed/score_summary_20250821_184433.json")
    if data:
        score = data.get("score", 0)
        w = MODULE_WEIGHTS["btc_tweets"] / total_weight
        components.append({"name": "btc_tweets", "score": score, "weight": w, "weighted_score": score * w})
        weighted_sum += score * w

    # ✅ btcparser_telemetry
    data = load_json_file("../btcparser_telemetry/data/processed/flow_score_report.json")
    if data:
        score = data.get("final_score", 0)
        w = MODULE_WEIGHTS["btcparser_telemetry"] / total_weight
        components.append({"name": "btcparser_telemetry", "score": score, "weight": w, "weighted_score": score * w})
        weighted_sum += score * w

    # ✅ orderbook_score
    data = load_json_file("../orderbook_score/logs/latest.json")
    if data:
        score = data.get("score", 0)
        w = MODULE_WEIGHTS["orderbook_score"] / total_weight
        components.append({"name": "orderbook_score", "score": score, "weight": w, "weighted_score": score * w})
        weighted_sum += score * w

    # ✅ google_trends
    data = load_json_file("../google_trends/data/processed/analyzed_tmp.json")
    if data:
        score = data.get("score", 0)
        w = MODULE_WEIGHTS["google_trends"] / total_weight
        components.append({"name": "google_trends", "score": score, "weight": w, "weighted_score": score * w})
        weighted_sum += score * w

    # ✅ crypto_sentiment_engine
    data = load_json_file("../crypto_sentiment_engine/data/processed/news_score_latest.json")
    if data:
        score = data.get("score", 0)
        w = MODULE_WEIGHTS["crypto_sentiment_engine"] / total_weight
        components.append({"name": "crypto_sentiment_engine", "score": score, "weight": w, "weighted_score": score * w})
        weighted_sum += score * w

    # ✅ trends_module
    data = load_json_file("../trends_module/reports/btc_trend_score.json")
    if data:
        score = data.get("score", 0)
        w = MODULE_WEIGHTS["trends_module"] / total_weight
        components.append({"name": "trends_module", "score": score, "weight": w, "weighted_score": score * w})
        weighted_sum += score * w

    return {
        "timestamp_utc": datetime.utcnow().isoformat(),
        "final_score": round(weighted_sum, 2),
        "components": components
    }

if __name__ == "__main__":
    result = calculate_final_score()
    print(json.dumps(result, indent=2, ensure_ascii=False))
