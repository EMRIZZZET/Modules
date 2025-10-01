# -*- coding utf-8. -*-
"""
llm/classifier.py
OpenAı ile Toplu batch hashtag sınıflandırma.
- girdi : benzersiz, normalize hashtag listesi
-çıkıs : { "#bitcoin": {"is_crypto": True, "confidence": 0.97, "reason": "..."}, ... }

tasarım notları:
-cache yok {ben böyle istedim}. her calıstırmada tüm taglar llme gider.
-büyük listeler için batch li calıstır (LLM_BATCH_SIZE)
- sağlam json parse: code fenceleri başa sona ek metinleri temizler
-Retry/backoff: 429/5xx ve geçici ağ/parsning hatalarında bir kaç kere dener

"""
 
from __future__ import annotations

import os
import json
import time
import random
from typing import List,Dict,Any

from dotenv import load_dotenv
from openai import OpenAI
from openai._exceptions import RateLimitError,APIConnectionError,APIStatusError

from config.settings import OPENAI_MODEL,LLM_TEMP,LLM_MAX_TOKENS,LLM_BATCH_SIZE
from core.utils import normalize_tag # aynı normalize kuralını her yer de kullanlım,

#------------------------------
# sistem ve kullanıcı yönergesi
#------------------------------
 
SYS_PROMPT = (
    "You are a precise classifier for trending hashtags.\n"
    "For EACH hashtag, decide if it is about CRYPTOCURRENCY.\n"
    "Return STRICT JSON ONLY with this schema:\n"
    "{\"items\":[{\"tag\":\"#...\",\"is_crypto\":true|false,\"confidence\":0..1,\"reason\":\"<=160 chars\"}]}\n"
    "Rules:\n"
    "- Consider tickers (BTC, ETH, SOL...), project names (Bitcoin, Ethereum, Solana...), exchanges, Web3/DeFi/NFT.\n"
    "- Disambiguate generic terms (e.g., #base) — mark true only if it's about Coinbase L2 or similar crypto project.\n"
    "- Non-crypto finance (stocks/forex) is false.\n"
    "- Be concise; confidence reflects certainty.\n"
)

USER_INSTRUCTION = {
    "instruction": "Classify hashtags as cryptocurrency-related or not.",
    "format": {"items": [{"tag": "string", "is_crypto": "bool", "confidence": "0..1", "reason": "string<=160"}]},
}

# -----------------------
# yardımcılar
# -----------------------

def _chunks(lst: List[str],n:int) -> List[List[str]]:
    """ listeyi n lin parçalara böler (son parça daha küçük olabilir)"""
    return [lst[i:i + n] for i in range(0,len(lst),n)]

def _strip_code_fence(s: str) -> str:
    """ json gibi fencleri ve bastaki json ibaresini temizler"""
    s = (s or "").strip()
    if s.startswith("```"):
        s = s.strip("`") # tüm backtikleri kırp
        #bazı modelleri ilk satırda "json " yazabiliyor -> temizle
        if s.lower().startswith("json"):
            s = s[4:].strip()
    return s

def _safe_float(x: Any, default : float = 0.5) -> float:
    """floata dönüştür 0..1 arasında kırp"""
    try:
        v = float(x)
    except Exception :
        v = default
    return max(0.0,min(1.0,v))


def _postprocess_items(items: List[Dict[str,Any]], batch_tags: List[str]) -> Dict[str,Dict[str,Any]]:
    """
    LLm den gelen items dizisini normalize eder.
    tag alanını normalize
    confidance clamp 0..1
    reason kısaltma
    cevapta eksik kalan taglar için conservative fallback (is_crypto = false)
    """
    out: Dict[str,Dict[str,Any]] = {}

    #llm i döndürdüklerini işle
    for it in (items or []) :
        tag = normalize_tag(it.get("tag",""))
        if not tag:
            continue
        rec = {
            "is_crypto": bool(it.get("is_crypto",False)),
            "confidance": _safe_float(it.get("confidance",0.5)),
            "reason" : (it.get("reason") or "")[:160],
        }
        out[tag] = rec

    #batch te gönderdiğimiz ama cevapta görünmeyen tagler -> conservative fallback
    for t in batch_tags:
        if t not in out:
            out[t] = {"is_crypto": False,"confidance": 0.3, "reason":"missing_in_response_fallback"}
    return out


#----------------------------
# Ana apı
#----------------------------

def classify(tags: List[str]) -> Dict[str, Dict[str,Any]]:
    """
    openaı ile toplu sınıflandırma
    :param tags: benzersiz normalize edilmemiş olabilir (# ve case fark etmez) tag listesi
    :return: {tag: {"is_crypto":bool,"confidance":float, "reason":str}}
    """
    load_dotenv() # .env den open_ai_api_key vs al
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY missing (set in environment or .env)")
    
    client = OpenAI(api_key= os.getenv("OPENAI_API_KEY"))

    # 1) Normalize + tekilleştirir + sıfır/boşları at
    norm_unique = []
    seen = set()
    for t in tags:
        n = normalize_tag(t)
        if not n or n in seen:
            continue
        seen.add(n)
        norm_unique.append(n)

    # 2) Batchleyip gönder
    result : Dict[str,Dict[str,Any]]= {}
    for batch in _chunks(norm_unique,int(LLM_BATCH_SIZE)):
        user_payload = dict(USER_INSTRUCTION)
        user_payload["hashtags"] = batch

        #retry/backoff (lineer/eksponansiyel küçük bir dizi)
        delays = [6,3,2,4,8]
        last_err = None

        for d in delays:
            if d:
                time.sleep(d + random.uniform(0.05,0.35))
            try:
                resp = client.chat.completions.create(
                    model=OPENAI_MODEL,
                    temperature=float(LLM_TEMP),
                    max_tokens=int(LLM_MAX_TOKENS),
                    messages=[
                        {"role":"system","content":SYS_PROMPT},
                        {"role":"user","content":json.dumps(user_payload,ensure_ascii=False)},
                    ],
                )
                content = resp.choices[0].message.content or ""
                content = _strip_code_fence(content)
                data = json.loads(content)

                items = data.get("items",[])
                batch_out = _postprocess_items(items,batch)
                result.update(batch_out)
                break # basarılı
            except (RateLimitError,APIConnectionError,APIStatusError, json.JSONDecodeError) as e:
                last_err = str(e)
                continue

        # Retry lar da biter ve hiç item üretemezsek -> tamamını conservative fallback yap
        if not any(t in result for t in batch):
            for t in batch:
                result[t] = {"is_crypto":False,"confidance":0.3,"reason":f"fallback:{last_err or 'unknow error'}"}

    return result

        














