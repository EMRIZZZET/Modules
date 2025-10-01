# -*- coding: utf-8 -*-
"""
llm/classifier.py
BTC-only mod: Hashtag listesi -> Bitcoin ile ilgili olanları bul (tek/az LLM çağrısı).
- Bariz BTC etiketlerini (heuristic) önce ayıklar, kalanları LLM'e toplu sorar.
- Çıktıyı scorer uyumu için labels map'e çevirmek üzere yardımcı fonksiyon sağlar.
"""

from __future__ import annotations

import os, json, time, random
from typing import Dict, Any, List, Set

from openai import OpenAI
from config.settings import OPENAI_MODEL, LLM_TEMP, LLM_MAX_TOKENS, LLM_BATCH_SIZE

# ---- Heuristic: bariz BTC tag'leri ----
_FIAT_SUFFIXES = {
    "usd","usdt","try","eur","gbp","jpy","idr","inr","brl","aud","cad","chf","cny","rub","mxn","ngn"
}
_BTC_PREFIXES = (
    "#bitcoin", "#btc", "#sats", "#satoshi", "#satoshis",
    "#lightning", "#ln", "#lnurl", "#lnbits",
    "#taproot", "#ordinals", "#brc20", "#runes", "#runestone",
    "#halving", "#bitcoinetf", "#btcetf",
)

def _is_btc_hashtag(tag: str) -> bool:
    """Normalize (#..., lowercase) bir hashtag Bitcoin ile ilgili mi? (hızlı kontrol)"""
    t = (tag or "").strip().lower()
    if not t.startswith("#"):
        return False
    for p in _BTC_PREFIXES:
        if t.startswith(p):
            return True
    if t.startswith("#btc") and len(t) > 4:
        suf = t[4:]
        if suf.isalpha() and suf in _FIAT_SUFFIXES:  # örn: #btcusd, #btctry
            return True
    return False

# ---- LLM prompt (BTC-only) ----
SYSTEM_PROMPT = """You are a strict Bitcoin-only hashtag filter.

Given a JSON array of hashtags from world trends (any languages), return ONLY those that are
about Bitcoin specifically (BTC, the Bitcoin network/protocol, Lightning, Ordinals, BRC-20, Taproot, halving, Bitcoin ETF).
EXCLUDE everything that is not Bitcoin-specific:
- Altcoins (ETH, SOL, XRP, BNB, etc.) → EXCLUDE
- Generic crypto/Web3/Blockchain/DeFi/NFT topics not explicitly about Bitcoin → EXCLUDE

Respond with STRICT JSON:
{"btc_tags": ["#bitcoin", "#btc", ...], "count": <int>, "confidence_mean": <float 0..1>}
Do not add extra fields. Keep hashtags exactly as in input (case preserved).
"""

USER_TEMPLATE = """Here are the hashtags (JSON array). Return exactly the JSON schema above:

{tags_json}
"""

def _safe_json(s: str) -> Dict[str, Any]:
    s = (s or "").strip()
    if s.startswith("```"):
        s = s.strip("`").replace("json", "", 1).strip()
    try:
        return json.loads(s)
    except Exception:
        first, last = s.find("{"), s.rfind("}")
        if first != -1 and last != -1 and last > first:
            try:
                return json.loads(s[first:last+1])
            except Exception:
                pass
    return {}

def _chunk(lst: List[str], n: int) -> List[List[str]]:
    return [lst[i:i+n] for i in range(0, len(lst), n)]

def detect_btc_set(tags: List[str]) -> Dict[str, Any]:
    """
    Tek/az sayıda LLM çağrısı ile BTC tag seti döndür.
    - Önce barizleri heuristic ile alır.
    - Kalanları LLM'e toplu sorar.
    """
    tags = [t for t in (tags or []) if isinstance(t, str) and t.strip()]
    if not tags:
        return {"btc_tags": [], "count": 0, "confidence_mean": 0.0}

    # 1) Heuristic prefilter
    obvious: Set[str] = {t for t in tags if _is_btc_hashtag(t)}
    rest: List[str] = [t for t in tags if t not in obvious]

    # 2) LLM (sadece 'rest' için)
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    per_call = max(50, min(800, int(LLM_BATCH_SIZE)))
    parts = _chunk(rest, per_call) if rest else []

    combined: Set[str] = set(obvious)
    confidences: List[float] = []

    for part in parts:
        user_msg = USER_TEMPLATE.format(tags_json=json.dumps(part, ensure_ascii=False, indent=2))
        delays = [0, 1, 2, 4]
        content = ""
        for d in delays:
            if d:
                time.sleep(d + random.uniform(0.05, 0.2))
            try:
                resp = client.chat.completions.create(
                    model=OPENAI_MODEL,
                    temperature=float(LLM_TEMP),
                    max_tokens=int(LLM_MAX_TOKENS),
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                    ],
                )
                content = (resp.choices[0].message.content or "").strip()
                break
            except Exception:
                continue

        data = _safe_json(content)
        part_tags = data.get("btc_tags") if isinstance(data, dict) else None
        if isinstance(part_tags, list):
            for t in part_tags:
                if isinstance(t, str) and t in part:
                    combined.add(t)
            try:
                confidences.append(max(0.0, min(1.0, float(data.get("confidence_mean")))))
            except Exception:
                pass

    mean_conf = (sum(confidences) / len(confidences)) if confidences else (1.0 if obvious and not parts else 0.75)
    btc_list = list(combined)
    return {"btc_tags": btc_list, "count": len(btc_list), "confidence_mean": round(mean_conf, 3)}

def to_labels_map_btc(all_tags: List[str], btc_tags: List[str], default_conf: float = 1.0) -> Dict[str, Dict[str, Any]]:
    """
    Scorer uyumu için: BTC list → labels dict
    (scorer 'is_crypto' alanını okuyor; burada 'BTC ise True' set ediyoruz)
    """
    btc_set = set(btc_tags or [])
    labels: Dict[str, Dict[str, Any]] = {}
    for t in all_tags:
        if t in btc_set:
            labels[t] = {"is_crypto": True,  "confidence": float(default_conf), "reason": "btc-only"}
        else:
            labels[t] = {"is_crypto": False, "confidence": 0.0,             "reason": "btc-only"}
    return labels
