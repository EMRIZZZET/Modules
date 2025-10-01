# analyzer/gpt_analyzer.py
# -*- coding: utf-8 -*-
"""
Scraper çıktılarındaki metinleri OpenAI'ye analiz ettirip
data/processed/analyzed.jsonl üretir (Structured Outputs, strict JSON Schema).
"""

from __future__ import annotations
import os, json, time, argparse, hashlib, random
from pathlib import Path
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv
from openai import OpenAI

# .env yükle (proje kökü: crypto_sentiment_engine/.env)
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# OpenAI client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ---- Config ----
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-2024-08-06")
MAX_BODY_CHARS = 6000
OUT_DIR = Path("data/processed")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# STRICT JSON Schema — tüm anahtarlar required; bilgi yoksa null dönebilir
SCHEMA = {
    "type": "object",
    "properties": {
        "asset": {"type": "string", "enum": ["BTC"]},
        "source_type": {"type": "string", "enum": ["news","analysis","technical","chat","tv_idea"]},
        "direction": {"type": "string", "enum": ["bullish","bearish","neutral"]},
        "sentiment": {"type": "string", "enum": ["positive","negative","neutral"]},
        "hype": {"type": "string", "enum": ["hype","fud","neutral"]},
        "impact_score": {"type": "integer", "minimum": 0, "maximum": 100},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "time_horizon": {"type": "string", "enum": ["hours","days","weeks"]},
        "topics": {"type": "array", "items": {"type": "string"}},
        "reason": {"type": "string"},
        "published_at": {"type": ["string","null"]},
        "url": {"type": ["string","null"]},
        "source_name": {"type": ["string","null"]}
    },
    "required": [
        "asset","source_type","direction","sentiment","hype",
        "impact_score","confidence","time_horizon","topics","reason",
        "published_at","url","source_name"
    ],
    "additionalProperties": False
}

SYSTEM_RUBRIC = """You are a senior crypto market analyst.
Rules:
- Use ONLY provided text/metadata; no fabrication.
- Keep 'reason' concise (1-2 sentences). No chain-of-thought.
- Be conservative; if unsure, choose 'neutral'.
- 'impact_score': short/mid-term BTC price impact (0-100).
- 'confidence': 0..1 for evidence clarity/quality.
- Sensational -> hype='hype'; fear-mongering/rumor -> hype='fud'.
- 'time_horizon': hours (intraday), days (news cycle), weeks (theme/policy).
"""

def _safe_text(x: Optional[str]) -> str:
    if not x:
        return ""
    return x.strip()[:MAX_BODY_CHARS]

def _build_user_prompt(item: Dict[str, Any]) -> str:
    md = {
        "source_type": item.get("source_type"),
        "source_name": item.get("source_name"),
        "title": item.get("title"),
        "published_at": item.get("published_at"),
        "url": item.get("url"),
    }
    body = _safe_text(item.get("text") or item.get("content") or item.get("body") or "")
    return (
        "Analyze the following crypto-related content for BTC.\n"
        f"METADATA: {json.dumps(md, ensure_ascii=False)}\n\n"
        f"TEXT:\n{body}\n"
    )

def _analyze_with_retries(messages, *, max_tokens=400, temperature=0.1, retries=3):
    delay = 1.0
    for attempt in range(1, retries + 1):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "ArticleAnalysis", "strict": True, "schema": SCHEMA}
                },
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return json.loads(resp.choices[0].message.content)  # Structured Outputs -> JSON string
        except Exception as e:
            msg = str(e)
            # Şema hatası ise tekrar denemeye gerek yok
            if "Invalid schema" in msg or "response_format" in msg:
                raise
            if attempt == retries:
                raise
            time.sleep(delay + random.uniform(0, 0.5))
            delay *= 2

def analyze_one(item: Dict[str, Any]) -> Dict[str, Any]:
    messages = [
        {"role": "system", "content": SYSTEM_RUBRIC},
        {"role": "user", "content": _build_user_prompt(item)}
    ]
    res = _analyze_with_retries(messages)
    # Giriş metadata ile eksikleri tamamla
    res["published_at"] = res.get("published_at") or item.get("published_at")
    res["url"] = res.get("url") or item.get("url")
    res["source_name"] = res.get("source_name") or item.get("source_name")
    return res

# ---- I/O normalize ----
def _coerce_items_from_file(p: Path, source_type_hint: str) -> List[Dict[str, Any]]:
    data = []
    if p.suffix == ".jsonl":
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                data.append(json.loads(line))
    else:
        data = json.loads(p.read_text(encoding="utf-8"))

    items: List[Dict[str, Any]] = []
    seq = data if isinstance(data, list) else data.get("items", [])
    for x in seq:
        item = {
            "title": x.get("title") or x.get("headline") or x.get("idea_title"),
            "text": (
                x.get("text") or x.get("content_text") or x.get("content")
                or x.get("idea_body") or x.get("comment") or x.get("analysis_text")
            ),
            "url": x.get("url"),
            "published_at": x.get("date") or x.get("published_at") or x.get("time"),
            "source_name": x.get("source") or p.stem,
            "source_type": x.get("source_type") or source_type_hint,
        }
        if (item.get("text") or "") and item["source_type"]:
            items.append(item)
    return items

def load_all_raw(raw_dir: Path) -> List[Dict[str, Any]]:
    mapping = {
        "investing_news.json": "news",
        "investing_analysis.json": "analysis",
        "investing_technical.json": "technical",
        "investing_chat.json": "chat",
        "investing_chat.jsonl": "chat",
        "tradingview_ideas.json": "tv_idea",
    }
    out: List[Dict[str, Any]] = []
    for fname, stype in mapping.items():
        p = raw_dir / fname
        if p.exists():
            out.extend(_coerce_items_from_file(p, stype))
    return out

def _fingerprint(item: Dict[str, Any]) -> str:
    key = f"{(item.get('url') or '').lower()}|{(item.get('title') or '').lower()}"
    return hashlib.md5(key.encode("utf-8")).hexdigest()

def main():
    global MODEL  # <<< önemli: başa aldık

    ap = argparse.ArgumentParser()
    ap.add_argument("--in-dir", default="data/raw", help="Ham JSON klasörü")
    ap.add_argument("--out", default="data/processed/analyzed.jsonl", help="Çıktı JSONL")
    ap.add_argument("--limit", type=int, default=0, help="İlk N kaydı işle (0=hepsi)")
    ap.add_argument("--no-dedupe", action="store_true", help="Aynı url+title tekrarlarını da işle")
    ap.add_argument("--temp", type=float, default=0.1, help="Model sıcaklığı")
    ap.add_argument("--model", default=MODEL, help="OpenAI model adı (varsayılan env/ayar)")
    args = ap.parse_args()

    # Modeli güncelle
    MODEL = args.model

    items = load_all_raw(Path(args.in_dir))

    # dedupe (url+title)
    seen = set()
    filtered: List[Dict[str, Any]] = []
    for it in items:
        if args.no_dedupe:
            filtered.append(it)
            continue
        fp = _fingerprint(it)
        if fp in seen:
            continue
        seen.add(fp)
        filtered.append(it)

    if args.limit > 0:
        filtered = filtered[:args.limit]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", encoding="utf-8") as f:
        for i, item in enumerate(filtered, 1):
            try:
                res = analyze_one(item)
                f.write(json.dumps(res, ensure_ascii=False) + "\n")
            except Exception as e:
                print(f"[WARN] analyze fail #{i}: {e}")
            time.sleep(0.3)  # rate-limit'e saygı

if __name__ == "__main__":
    main()
