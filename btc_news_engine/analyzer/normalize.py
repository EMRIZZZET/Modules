
from datetime import datetime, timezone
from typing import Optional, Dict, Any

def _parse_dt(dt: str) -> datetime:
    try:
        if dt.endswith("Z"):
            dt = dt.replace("Z", "+00:00")
        return datetime.fromisoformat(dt)
    except Exception:
        return datetime.now(timezone.utc)

def word_count(text: Optional[str]) -> int:
    if not text:
        return 0
    return sum(1 for _ in text.split())

def normalize_item(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    src = (item.get("source") or "").lower().strip()
    url = item.get("url")
    title = (item.get("title") or "").strip()
    content = (item.get("content") or "").strip()
    summary = (item.get("summary") or "").strip()
    published_at = item.get("published_at") or ""

    if not url or not title:
        return None

    dt = _parse_dt(published_at)
    if not dt.tzinfo:
        dt = dt.replace(tzinfo=timezone.utc)

    return {
        "id": item.get("id") or f"{src}:{hash(url)}",
        "source": src,
        "url": url,
        "title": title,
        "summary": summary,
        "content": content,
        "published_at": dt.isoformat(),
        "authors": item.get("authors") or [],
        "tickers": item.get("tickers") or [],
        "lang": (item.get("lang") or "en").lower(),
    }
