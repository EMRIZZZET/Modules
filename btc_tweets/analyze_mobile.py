# analyze_mobile.py
import os, sys, json, glob, time, random, datetime, argparse
from typing import Dict, Any, Iterable, List, Optional
from dotenv import load_dotenv
from openai import OpenAI
from openai._exceptions import RateLimitError, APIConnectionError, APIStatusError

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
TEMPERATURE = float(os.getenv("LLM_TEMP", "0.2"))
MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "300"))
INPUT_TRUNCATE_CHARS = int(os.getenv("INPUT_TRUNCATE_CHARS", "800"))

IN_DIR = os.path.join("data", "raw")
OUT_DIR = os.path.join("data", "processed")
os.makedirs(OUT_DIR, exist_ok=True)

SYSTEM_PROMPT = """You are a crypto market analyst. Score each tweet's BTC sentiment on a 0-100 'bullishness' scale.
0=very bearish, 50=neutral, 100=very bullish. Be concise and consistent. Output STRICT JSON only.
Consider: directionality (bull/bear), confidence, evidence (catalysts, data), and context hints (emojis, hashtags).
Also extract short metadata (stance, tags, coins)."""

USER_PROMPT_TEMPLATE = """Tweet text: {tweet_text}

Return a single-line JSON object with keys:
- score: integer 0..100 (bullishness toward BTC)
- stance: "bearish" | "neutral" | "bullish"
- confidence: float 0..1 (your confidence)
- rationale: short string (<= 200 chars)
- tags: array of strings (e.g., ["news","analysis","meme","macro","shill","giveaway"])
- coins: array of tickers mentioned (e.g., ["BTC","ETH"])

Rules:
- If tweet is about crypto but not BTC-specific, still infer BTC impact if possible (macro/reg impact).
- If language is not English, infer sentiment from content anyway.
- If empty/garbled, use score=50, stance="neutral", confidence<=0.3 with rationale="unclear".
- Respond with JSON only, no backticks, no commentary.
"""

def last_jsonl(path_glob: str) -> Optional[str]:
    files = sorted(glob.glob(path_glob))
    return files[-1] if files else None

def read_jsonl(path: str) -> Iterable[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    yield json.loads(line)
                except Exception:
                    continue

def safe_text(x: str) -> str:
    x = (x or "").strip()
    return x[:INPUT_TRUNCATE_CHARS] + (" …" if len(x) > INPUT_TRUNCATE_CHARS else "")

def call_llm(client: OpenAI, text: str) -> Dict[str, Any]:
    delays = [1, 2, 4, 8]
    for attempt, delay in enumerate([0] + delays):
        if delay:
            time.sleep(delay + random.uniform(0, 0.3))
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": USER_PROMPT_TEMPLATE.format(tweet_text=safe_text(text))}
                ]
            )
            content = resp.choices[0].message.content.strip()
            if content.startswith("```"):
                content = content.strip("`").replace("json", "", 1).strip()
            data = json.loads(content)
            data["score"] = int(max(0, min(100, int(data.get("score", 50)))))
            if data.get("stance") not in ("bearish", "neutral", "bullish"):
                s = data["score"]
                data["stance"] = "bullish" if s >= 60 else ("bearish" if s <= 40 else "neutral")
            data["confidence"] = max(0.0, min(1.0, float(data.get("confidence", 0.5))))
            if not isinstance(data.get("tags", []), list):
                data["tags"] = []
            if not isinstance(data.get("coins", []), list):
                data["coins"] = []
            return data
        except (RateLimitError, APIConnectionError, APIStatusError) as e:
            if attempt == len(delays):
                return {"score": 50, "stance": "neutral", "confidence": 0.2,
                        "rationale": "rate-limit or API error", "tags": [], "coins": [], "_err": str(e)}
        except Exception as e:
            if attempt == len(delays):
                return {"score": 50, "stance": "neutral", "confidence": 0.2,
                        "rationale": "parse error", "tags": [], "coins": [], "_err": str(e)}

def rule_based_fallback(text: str) -> Dict[str, Any]:
    t = text.lower()
    pos = any(w in t for w in ["ath","breakout","bull","pump","surge","rally","moon","🚀","🔥"])
    neg = any(w in t for w in ["dump","crash","bear","rekt","hack","ban","fraud","lawsuit"])
    score = 50
    if pos and not neg: score = 70
    if neg and not pos: score = 30
    if pos and "ath" in t: score = 85
    stance = "bullish" if score >= 60 else ("bearish" if score <= 40 else "neutral")
    return {"score": score, "stance": stance, "confidence": 0.4,
            "rationale": "rule-based quick guess", "tags": [], "coins": []}

def process_file(in_path: str, out_path: str, use_rule_fallback: bool = True) -> Dict[str, Any]:
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    total, ok = 0, 0
    with open(out_path, "w", encoding="utf-8") as out:
        for row in read_jsonl(in_path):
            total += 1
            text = row.get("text") or ""
            res = call_llm(client, text)
            if res.get("_err") and use_rule_fallback:
                rb = rule_based_fallback(text)
                res = {**rb, "_llm_err": res.get("_err")}
            out.write(json.dumps({**row, **res}, ensure_ascii=False) + "\n")
            ok += 1
    return {"ok": True, "count": ok, "in": in_path, "out": out_path}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_jsonl", nargs="?", help="data/raw/tweets_mobile_*.jsonl (boşsa en son dosya)")
    args = ap.parse_args()

    in_path = args.input_jsonl or last_jsonl(os.path.join(IN_DIR, "tweets_mobile_*.jsonl"))
    if not in_path or not os.path.exists(in_path):
        print(json.dumps({"ok": False, "error": "input jsonl not found"}))
        sys.exit(1)

    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d_%H%M%S")
    base = os.path.splitext(os.path.basename(in_path))[0]
    out_path = os.path.join(OUT_DIR, f"{base}__scored_{stamp}.jsonl")

    info = process_file(in_path, out_path)
    print(json.dumps(info, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
