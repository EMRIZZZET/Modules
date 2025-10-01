from __future__ import annotations
from datetime import datetime, timezone, date
from pathlib import Path
from typing import List, Dict
import time
import traceback

from bs4 import BeautifulSoup
from .base_scraper import BaseScraper

class CoinDeskScraper(BaseScraper):
    BASE_URL = "https://www.coindesk.com"
    LIST_URL = "https://www.coindesk.com/category/bitcoin/"  # BTC category

    def run(self, max_items: int = 30) -> List[Dict]:
        self.safe_get(self.LIST_URL)
        self.scroll_y(times=6, sleep=0.7)
        self.save_dump("coindesk_list")

        urls = self._collect_list_urls(limit=max_items)
        items: List[Dict] = []
        seen = set()
        for u in urls:
            if u in seen:
                continue
            seen.add(u)
            try:
                itm = self._parse_article(u)
                if itm:
                    items.append(itm)
            except Exception:
                self.save_dump("coindesk_err")
                self.logger.error("parse error: %s\n%s", u, traceback.format_exc())
        return items

    def _collect_list_urls(self, limit: int) -> List[str]:
        soup = self.soup()
        urls: List[str] = []
        # Selector may change over time; adjust when needed.
        for a in soup.select("a[data-testid='heading-link']"):
            href = a.get("href")
            if not href:
                continue
            if href.startswith("/"):
                href = self.BASE_URL.rstrip("/") + href
            if href not in urls:
                urls.append(href)
            if len(urls) >= limit:
                break
        self.logger.info("coindesk collected: %d urls", len(urls))
        return urls

    def _parse_article(self, url: str) -> Dict:
        self.safe_get(url, sleep=0.6)
        soup = self.soup()
        h1 = soup.select_one("h1")
        title = h1.get_text(strip=True) if h1 else None
        mdesc = soup.select_one("meta[name='description']")
        summary = mdesc.get("content") if mdesc else None
        paragraphs = [p.get_text(" ", strip=True) for p in soup.select("article p")]
        content = "\n".join(paragraphs)
        dt = None
        dt_el = soup.select_one("time[datetime]")
        if dt_el and dt_el.get("datetime"):
            dt = dt_el.get("datetime")
        published_at = dt or datetime.now(timezone.utc).isoformat()
        return {
            "id": f"coindesk:{hash(url)}",
            "source": "coindesk",
            "url": url,
            "title": title,
            "summary": summary,
            "content": content,
            "published_at": published_at,
            "authors": [],
            "tickers": ["BTC"],
            "lang": "en",
        }

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=30)
    args = ap.parse_args()

    s = CoinDeskScraper(name="coindesk", headless=True)
    try:
        items = s.run(max_items=args.max)
        out = Path("data/raw") / f"coindesk_{date.today().isoformat()}.jsonl"
        s.write_jsonl(out, items)
    finally:
        s.close()

if __name__ == "__main__":
    main()
