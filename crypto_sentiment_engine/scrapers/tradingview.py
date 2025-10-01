# scrapers/tradingview_ideas.py
# -*- coding: utf-8 -*-

import json
import re
import time
import random
from pathlib import Path
from datetime import datetime, timezone

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from scrapers.base_scraper import BaseScraper

DESKTOP_UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
]

DISCLAIMER_SNIPPETS = [
    "ICE Data services", "ICE Data Services", "FactSet", "©", "TradingView, Inc."
]

class TradingViewIdeasScraper(BaseScraper):
    def __init__(self, max_items: int = 10):
        super().__init__(name="tradingview_ideas", headless=True)
        self.base_url = "https://www.tradingview.com/ideas/"
        self.max_items = max_items
        self.output_path = Path("data/raw/tradingview_ideas.json")
        self.screenshot_landing = Path("screenshots/tradingview_ideas_landing.png")
        self.article_ss_dir = Path("screenshots/tv_ideas")
        self.article_ss_dir.mkdir(parents=True, exist_ok=True)
        self._force_desktop_ua()

    # ---------- UA ----------
    def _force_desktop_ua(self):
        try:
            ua = random.choice(DESKTOP_UAS)
            self.driver.execute_cdp_cmd(
                "Network.setUserAgentOverride",
                {"userAgent": ua, "acceptLanguage": "en-US,en;q=0.9,tr-TR;q=0.8", "platform": "Windows"},
            )
            self.driver.set_window_size(1366, 900)
            self.logger.info("🖥️ Desktop UA aktif: %s", ua)
        except Exception as e:
            self.logger.warning("UA override başarısız: %s", e)

    # ---------- Cookies ----------
    def _accept_cookies(self):
        try:
            el = self.driver.find_elements(By.CSS_SELECTOR, "[data-name='cookies-accept']")
            if el:
                el[0].click(); time.sleep(0.2); return
            texts = ["accept", "allow", "i agree", "kabul", "tümünü kabul et"]
            for tag in ["button", "a", "[role='button']"]:
                for c in self.driver.find_elements(By.CSS_SELECTOR, tag):
                    txt = (c.text or "").strip().lower()
                    if any(t in txt for t in texts):
                        try: c.click()
                        except Exception: self.driver.execute_script("arguments[0].click();", c)
                        time.sleep(0.2); return
        except Exception:
            pass

    # ---------- Link toplama ----------
    def _collect_idea_links(self):
        js = r"""
        const toAbs = (u) => {
          try { return new URL(u, location.origin).href; } catch(e) { return null; }
        };
        // 1) kart başlık linki (en sağlam)
        let anchors = Array.from(document.querySelectorAll("a[data-name='open-idea-popup']"));
        let urls = anchors.map(a => a.getAttribute("href")).filter(Boolean).map(toAbs).filter(Boolean);

        // 2) fallback: /chart/ başlıklı link
        if (urls.length < 5) {
          const cand = Array.from(document.querySelectorAll("a[href^='/chart/']"));
          for (const a of cand) {
            const href = a.getAttribute("href") || "";
            const txt  = (a.textContent || "").trim();
            if (href && txt.length > 8) urls.push(toAbs(href));
          }
        }

        // koleksiyon/landing filtre
        const bad = [
          /^https?:\/\/[^\/]+\/ideas\/?$/i,
          /\/ideas\/editors-picks\/?/i,
          /\/ideas\/community\/?/i,
          /\/ideas\/staff-picks\/?/i
        ];
        urls = urls.filter(u => u && !bad.some(rx => rx.test(u)));

        // uniq + sırayı koru
        const out = []; const seen = new Set();
        for (const u of urls) { if (!seen.has(u)) { seen.add(u); out.push(u); } }

        return out;
        """
        try:
            links = self.driver.execute_script(js)
        except Exception:
            links = []
        links = (links or [])[: self.max_items]
        self.logger.info("🔗 Toplanan idea linkleri: %d", len(links))
        return links

    # ---------- Read more (yalnızca içerik alanında!) ----------
    def _expand_read_more(self):
        try:
            # İçerik konteynerleri
            containers = []
            for sel in ["div[data-name='description']", "div[class*='idea__description']", "article div[class*='description']"]:
                containers += self.driver.find_elements(By.CSS_SELECTOR, sel)
            for box in containers:
                # kutu içinde read/show/continue more
                btns = box.find_elements(By.XPATH, ".//*[self::button or self::a or @role='button'][contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'read more') or contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'show more') or contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'continue reading') or contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'devamını oku') or contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'daha fazla')]")
                if btns:
                    try: btns[0].click()
                    except Exception: self.driver.execute_script("arguments[0].click();", btns[0])
                    time.sleep(0.3)
                    return
        except Exception:
            pass

    # ---------- JSON-LD & Meta fallback'ları ----------
    def _extract_from_jsonld_and_meta(self):
        data = {"title":"", "author":"", "publish_time":"", "description":""}
        # 1) JSON-LD blokları al
        try:
            blocks = self.driver.execute_script(
                "return Array.from(document.querySelectorAll('script[type=\"application/ld+json\"]')).map(s=>s.textContent);"
            ) or []
            for raw in blocks:
                try:
                    obj = json.loads(raw)
                except Exception:
                    continue
                # array ya da tek obje olabilir
                candidates = obj if isinstance(obj, list) else [obj]
                for c in candidates:
                    if not isinstance(c, dict):
                        continue
                    t = (c.get("@type") or "").lower()
                    if any(k in t for k in ["article","blogposting","newsarticle","creativework","socialmediaposting"]):
                        data["title"] = data["title"] or c.get("headline") or c.get("name") or ""
                        # author alanı object/array olabilir
                        au = c.get("author")
                        if isinstance(au, list) and au:
                            au = au[0]
                        if isinstance(au, dict):
                            data["author"] = data["author"] or au.get("name","")
                        elif isinstance(au, str):
                            data["author"] = data["author"] or au
                        data["publish_time"] = data["publish_time"] or c.get("datePublished") or c.get("dateCreated") or ""
                        data["description"] = data["description"] or c.get("description") or ""
                if data["title"] and (data["author"] or data["publish_time"]):
                    break
        except Exception:
            pass
        # 2) Meta fallback (OG/Twitter)
        try:
            meta = self.driver.execute_script("""
                const pick = (sel, attr) => {
                    const el = document.querySelector(sel);
                    return el ? el.getAttribute(attr) || "" : "";
                };
                return {
                    og_title:  pick("meta[property='og:title']","content"),
                    tw_title:  pick("meta[name='twitter:title']","content"),
                    og_desc:   pick("meta[property='og:description']","content"),
                    tw_desc:   pick("meta[name='twitter:description']","content"),
                    article_ts: pick("meta[property='article:published_time']","content")
                };
            """) or {}
            if not data["title"]:
                data["title"] = meta.get("og_title") or meta.get("tw_title") or ""
            if not data["publish_time"]:
                data["publish_time"] = meta.get("article_ts") or ""
            if not data["description"]:
                data["description"] = meta.get("og_desc") or meta.get("tw_desc") or ""
        except Exception:
            pass
        return data

    # ---------- Detay çıkar ----------
    def _extract_article(self, url: str, idx: int):
        # Git
        try:
            self.driver.set_page_load_timeout(25)
            self.driver.get(url)
        except Exception:
            try: self.driver.execute_cdp_cmd("Page.stopLoading", {})
            except Exception: pass

        # Body
        try:
            WebDriverWait(self.driver, self.timeout).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        except TimeoutException:
            self.logger.warning("⏳ Body geç geldi: %s", url)
        time.sleep(0.5)
        self._accept_cookies(); time.sleep(0.2)

        # min scroll
        try: self.driver.execute_script("window.scrollTo(0, 200);")
        except Exception: pass
        time.sleep(0.2)
        self._expand_read_more()

        # SS
        try:
            ss = self.article_ss_dir / f"{idx:03}.png"
            self.driver.save_screenshot(str(ss))
        except Exception:
            pass

        # --- 1) Önce doğrudan DOM'dan ---
        title, author, publish_time, symbol = "", "", "", ""
        for sel in ["h1[data-name='post-title']", "[data-name='post-header'] h1", "article h1", "h1[class*='title']"]:
            els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            if els and els[0].text.strip():
                title = els[0].text.strip(); break

        for sel in ["[data-name='author-link']", "[data-name='user-name']", "a[href^='/u/']", "[itemprop='author'] a"]:
            els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            if els and els[0].text.strip():
                author = els[0].text.strip().replace("by ", "").strip(); break

        els = self.driver.find_elements(By.CSS_SELECTOR, "time[datetime]")
        if els:
            publish_time = els[0].get_attribute("datetime") or els[0].text.strip()
        if not publish_time:
            for sel in ["time", "[data-name='time']"]:
                els = self.driver.find_elements(By.CSS_SELECTOR, sel)
                if els and els[0].text.strip():
                    publish_time = els[0].text.strip(); break

        for sel in ["a[href*='/symbols/']", "[data-name='symbol'] a", "a[data-name='ticker']"]:
            els = self.driver.find_elements(By.CSS_SELECTOR, sel)
            if els and els[0].text.strip():
                symbol = els[0].text.strip(); break

        # İçerik paragrafları
        paras = []
        for sel in [
            "div[data-name='description'] p",
            "div[class*='idea__description'] p",
            "article div[class*='description'] p",
            "div[itemprop='articleBody'] p",
            "div[data-name='post-content'] p",
        ]:
            for p in self.driver.find_elements(By.CSS_SELECTOR, sel):
                txt = p.text.strip()
                if txt and not any(s in txt for s in DISCLAIMER_SNIPPETS):
                    paras.append(txt)
            if paras: break
        content = "\n".join(paras)

        # --- 2) Eksikse JSON-LD/meta fallback ---
        if not title or not author or not publish_time or not content:
            meta = self._extract_from_jsonld_and_meta()
            title = title or meta.get("title","")
            author = author or meta.get("author","")
            publish_time = publish_time or meta.get("publish_time","")
            if not content and meta.get("description"):
                content = meta["description"]

        # --- 3) Sembol URL'den (fallback) ---
        if not symbol:
            m = re.search(r"/chart/([A-Z0-9\.\-_]+)/", url, re.I)
            if m:
                symbol = m.group(1)

        # Debug: tamamen boşsa HTML kaydet
        if not title and not content:
            errp = Path(f"logs/html_errors/tv_{idx:03}.html")
            errp.parent.mkdir(parents=True, exist_ok=True)
            try: errp.write_text(self.driver.page_source, encoding="utf-8")
            except Exception: pass

        return {
            "url": url,
            "title": title or "⛔ Title not found",
            "author": author,
            "publish_time": publish_time,
            "symbol": symbol,
            "content": content,
        }

    # ---------- Run ----------
    def run(self):
        self.logger.info("📰 TradingView Ideas başlıyor…")
        # Aç
        try:
            self.driver.set_page_load_timeout(25)
            self.driver.get(self.base_url)
        except Exception:
            try: self.driver.execute_cdp_cmd("Page.stopLoading", {})
            except Exception: pass

        # Body + cookie
        try:
            WebDriverWait(self.driver, self.timeout).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        except TimeoutException:
            self.logger.warning("⏳ Body geç geldi (devam).")
        time.sleep(0.6)
        self._accept_cookies(); time.sleep(0.2)

        # Lazy tetik
        try: self.driver.execute_script("window.scrollTo(0, 300);")
        except Exception: pass
        time.sleep(0.4)

        # Landing SS
        self.screenshot_landing.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.driver.save_screenshot(str(self.screenshot_landing))
            self.logger.info("📸 Landing SS: %s", self.screenshot_landing)
        except Exception:
            pass

        # Linkler
        links = self._collect_idea_links()
        if not links:
            self.logger.warning("⚠️ Link bulunamadı, boş yazıyorum.")
            self.output_path.parent.mkdir(parents=True, exist_ok=True)
            self.output_path.write_text("[]", encoding="utf-8")
            self.quit(); return

        # Detaylar
        out = []
        for i, url in enumerate(links, start=1):
            self.logger.info("➡️ %02d/%02d: %s", i, len(links), url)
            try:
                art = self._extract_article(url, i)
                out.append(art)
            except Exception as e:
                self.logger.error("❌ Makale çekilemedi: %s | %s", url, e)
            time.sleep(0.6)

        payload = {
            "source": self.base_url,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "count": len(out),
            "items": out,
        }
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.logger.info("💾 Kayıt: %s | %d adet", self.output_path, len(out))

        self.quit()


if __name__ == "__main__":
    TradingViewIdeasScraper().run()
