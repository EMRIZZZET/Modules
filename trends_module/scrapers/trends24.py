# -*- coding: utf-8 -*-
"""
scrapers/trends24.py
Trends24’ten hashtag trendlerini çeker (anti-bot için UA rotasyonu + sade retry).
- "WW" veya "" → ana sayfa (global)
- Diğer değerler → /{slug}/ (örn: "turkey", "united-states")
- En güncel snapshot genelde ilk .trend-card’dır; önce onu okur,
  ardından diğer kartlardan EKSİK olan etiketleri sırayı bozmadan ekler.
- Sadece '#' ile başlayanları alır, normalize eder (# + lowercase + no-space) ve tekilleştirir.
"""

from __future__ import annotations

import logging
import random
import time
from typing import List

import requests
from bs4 import BeautifulSoup

from core.utils import normalize_tag
from config.settings import TRENDS24_BASE, REGIONS  # << LOCALES YOK!

log = logging.getLogger(__name__)

# 🧠 User-Agent rotasyonu (anti-bot için)
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:115.0) Gecko/20100101 Firefox/115.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 12; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:115.0) Gecko/20100101 Firefox/115.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
]


# ---------------------------
# HTTP yardımcıları (local)
# ---------------------------
def _headers() -> dict:
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Connection": "close",
        "Referer": "https://trends24.in/",
    }


def _http_get(url: str, retries: int = 3, timeout: int = 15) -> str:
    last_err = None
    for attempt in range(retries):
        try:
            resp = requests.get(url, headers=_headers(), timeout=timeout)
            if resp.status_code == 200 and resp.text:
                return resp.text
            last_err = f"status={resp.status_code}"
        except requests.RequestException as e:
            last_err = f"exception={e!r}"
        time.sleep((2 ** attempt) + random.uniform(0.05, 0.35))
    raise RuntimeError(f"GET failed for {url} after {retries} retries: {last_err}")


# ---------------------------
# HTML parse yardımcıları
# ---------------------------
def _build_url(locale: str) -> str:
    """'WW' veya '' için kök; diğerlerinde '/{slug}/'."""
    if locale in ("WW", "", None):
        return f"{TRENDS24_BASE}/"
    return f"{TRENDS24_BASE}/{locale}/"


def _select_all_lists(soup: BeautifulSoup) -> List[BeautifulSoup]:
    """Sayfadaki trend listelerini sırayla döndürür."""
    lists: List[BeautifulSoup] = []
    for card in soup.select(".trend-card"):
        lst = card.select_one(".trend-card__list")
        if lst:
            lists.append(lst)
    if not lists:
        lists = soup.select(".trend-card__list")
    return lists


def _extract_hashtags_from_lists(lists: List[BeautifulSoup]) -> List[str]:
    """İlk listedeki sıralamayı temel al, sonraki listelerden eksik olanları sona ekle."""
    out: List[str] = []
    seen = set()

    if lists:
        # 1) En güncel liste
        for a in lists[0].select("a"):
            raw = (a.get_text(strip=True) or "")
            if not raw.startswith("#"):
                continue
            tag = normalize_tag(raw)
            if tag and tag not in seen:
                seen.add(tag)
                out.append(tag)

        # 2) Diğer listeler
        for lst in lists[1:]:
            for a in lst.select("a"):
                raw = (a.get_text(strip=True) or "")
                if not raw.startswith("#"):
                    continue
                tag = normalize_tag(raw)
                if tag and tag not in seen:
                    seen.add(tag)
                    out.append(tag)

    # Fallback: hiç liste yoksa, çağıran tarafta soup üzerinden global tarama yapılır (gerekirse).
    return out


# ---------------------------
# Genel API
# ---------------------------
def get_hashtags_from_region(region: str) -> List[str]:
    """Eski API: region ("" = global) → normalized hashtag listesi."""
    url = f"{TRENDS24_BASE}/" if region in ("", None) else f"{TRENDS24_BASE}/{region}/"
    try:
        html = _http_get(url)
    except Exception as e:
        log.error(f"❌ {region or 'WW'} için veri alınamadı: {e}")
        return []

    soup = BeautifulSoup(html, "html.parser")
    lists = _select_all_lists(soup)
    tags = _extract_hashtags_from_lists(lists)

    # Ek fallback: hâlâ boşsa, tüm sayfadaki <a>#... taraması
    if not tags:
        for a in soup.select("a"):
            txt = (a.get_text(strip=True) or "")
            if txt.startswith("#"):
                t = normalize_tag(txt)
                if t not in tags:
                    tags.append(t)

    log.info(f"✅ {region or 'WW'} için {len(tags)} hashtag çekildi.")
    return tags


def fetch_locale(locale: str) -> List[str]:
    """Pipeline uyumu: 'WW'/'turkey'/... → normalized hashtag listesi."""
    region = "" if locale == "WW" else locale
    return get_hashtags_from_region(region)


def fetch_trending_hashtags() -> List[str]:
    """Eski API: Tüm REGIONS üzerinden benzersiz liste döndürür."""
    all_tags: List[str] = []
    for region in REGIONS:
        log.info(f"🌍 Bölge taranıyor: {region or 'WW'}")
        tags = get_hashtags_from_region(region)
        all_tags.extend(tags)

    unique = list(dict.fromkeys(all_tags))  # stable dedup
    log.info(f"🧮 Toplam {len(unique)} benzersiz hashtag bulundu.")
    return unique


# ---- CLI testi: dosyayı tek başına çalıştırmak istersen ----
if __name__ == "__main__":
    import argparse
    import datetime
    import config.settings as settings
    from core.utils import utcnow_iso, save_json

    logging.basicConfig(level=logging.INFO, format="🔧 [%(levelname)s] %(message)s")

    ap = argparse.ArgumentParser(description="Trends24 scraper (lokal test aracı).")
    ap.add_argument("-l", "--locale", action="append", help="Örn: -l WW -l turkey -l united-states")
    ap.add_argument("--all", action="store_true", help="config.settings LOCALES/REGIONS listesinin tamamını çek")
    ap.add_argument("--save", default=None, help="JSON çıktı şablonu: data/raw/trends_{stamp}.json")
    ap.add_argument("--preview", type=int, default=20, help="Konsolda gösterilecek ilk N (default 20)")
    args = ap.parse_args()

    # LOCALES varsa onu kullan; yoksa REGIONS'tan türet ("" → "WW")
    if args.all:
        if hasattr(settings, "LOCALES"):
            locales = list(settings.LOCALES)
        else:
            regions = getattr(settings, "REGIONS", [""])
            locales = ["WW" if r == "" else r for r in regions]
    else:
        locales = args.locale or ["WW"]

    per_locale = {}
    for loc in locales:
        tags = fetch_locale(loc)
        print(f"{loc:<16} -> {len(tags)} tag")
        if tags:
            print("   preview:", ", ".join(tags[:args.preview]))
        per_locale[loc] = tags

    if args.save:
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d_%H%M%S")
        out_path = args.save.format(stamp=stamp)
        save_json(out_path, {"timestamp_utc": utcnow_iso(), "locales": per_locale})
        print(f"saved: {out_path}")
