# -*- coding: utf-8 -*-
"""
core/utils.py
Ortak yardımcılar:
- HTTP GET (retry + backoff + jitter)
- Zaman damgası (UTC, ISO 8601)
- Hashtag normalize (# + trims + lowercase)
- JSON yaz/oku (otomatik klasör oluşturma)
"""

from __future__ import annotations

import os
import re
import json
import time
import random
import datetime
from typing import Any, List, Optional

import requests

# ---------------------
# User-Agent havuzu
# ---------------------
UA_POOL: List[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.4 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
]

def utcnow_iso() -> str:
    """UTC, timezone-aware ISO 8601 string döndürür."""
    return datetime.datetime.now(datetime.UTC).isoformat()

def ensure_dir(path: str) -> None:
    """Verilen yolun klasörünü (gerekirse) oluşturur."""
    d = path if os.path.isdir(path) else os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)

def save_json(path: str, obj: Any) -> None:
    """JSON dosyası yazar. İmza: (path, obj)"""
    ensure_dir(path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def read_json(path: str) -> Any | None:
    """JSON dosyası okur; yoksa None döner."""
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def http_get(url: str, retries: int = 3, timeout: int = 20) -> str:
    """
    Basit ama sağlam GET:
    - 200 dönene kadar en fazla 'retries' kez dener
    - Hata/5xx durumlarında exponential backoff + jitter uygular
    - Her denemede UA ve temel header'lar gönderir
    """
    last_err: Optional[str] = None
    for attempt in range(retries):
        try:
            resp = requests.get(
                url,
                headers={
                    "User-Agent": random.choice(UA_POOL),
                    "Accept-Language": "en-US,en;q=0.9",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Connection": "close",
                    "Referer": "https://trends24.in/",
                },
                timeout=timeout,
            )
            if resp.status_code == 200 and resp.text:
                return resp.text
            last_err = f"status={resp.status_code}"
        except requests.RequestException as e:
            last_err = f"exception={e!r}"
        time.sleep((2 ** attempt) + random.uniform(0.05, 0.35))
    raise RuntimeError(f"GET failed for {url} after {retries} retries: {last_err}")

def normalize_tag(tag: str) -> str:
    """
    Hashtag normalize:
    - Boşsa "" döner
    - Başında '#' yoksa ekler
    - Tüm whitespace'i siler
    - lowercase'e çevirir
    """
    t = (tag or "").strip()
    if not t:
        return ""
    if not t.startswith("#"):
        t = "#" + t
    t = re.sub(r"\s+", "", t)
    return t.lower()
