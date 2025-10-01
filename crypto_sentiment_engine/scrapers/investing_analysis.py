# scrapers/investing_analysis.py
# -*- coding: utf-8 -*-

import json
import time
from pathlib import Path
from urllib.parse import urlparse, urlunparse, urlencode, parse_qsl

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from scrapers.base_scraper import BaseScraper


class InvestingAnalysisScraper(BaseScraper):
    """
    Investing.com Bitcoin 'Analysis' sayfasındaki makaleleri çeker.
    - Sonsuz scroll + 'Load more' fallback
    - İçerik çıkarma: DOM -> JSON-LD -> AMP fallback
    """

    def __init__(self):
        super().__init__(name="investing_analysis", headless=True)
        self.base_url = "https://www.investing.com/crypto/bitcoin/analysis"
        self.output_path = Path("data/raw/investing_analysis.json")
        self.screenshot_landing = Path("screenshots/investing_analysis_landing.png")
        self.scroll_times = 5

    # ---- helpers ----
    def _click_gdpr_if_any(self):
        try:
            btns = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
            if btns:
                btns[0].click()
                self.logger.info("✅ GDPR kabul (direct)")
                time.sleep(0.2)
                return
            for fr in self.driver.find_elements(By.TAG_NAME, "iframe"):
                try:
                    self.driver.switch_to.frame(fr)
                    btns = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
                    if btns:
                        btns[0].click()
                        self.logger.info("✅ GDPR kabul (iframe)")
                        time.sleep(0.2)
                        break
                finally:
                    self.driver.switch_to.default_content()
        except Exception:
            pass

    def _to_amp_url(self, url: str) -> str:
        pr = urlparse(url)
        q = dict(parse_qsl(pr.query))
        q["amp"] = ""
        return urlunparse(pr._replace(query=urlencode(q, doseq=True)))

    def _extract_from_jsonld(self):
        try:
            scripts = self.driver.find_elements(By.CSS_SELECTOR, "script[type='application/ld+json']")
            for s in scripts:
                raw = (s.get_attribute("innerText") or s.get_attribute("textContent") or "").strip()
                if not raw:
                    continue
                try:
                    data = json.loads(raw)
                except Exception:
                    continue
                items = data if isinstance(data, list) else [data]
                for obj in items:
                    t = (obj.get("@type") or "").lower()
                    if "article" in t:
                        body = (obj.get("articleBody") or obj.get("description") or "").strip() or None
                        date = (obj.get("datePublished") or obj.get("dateCreated") or "").strip() or None
                        title = (obj.get("headline") or "").strip() or None
                        if body or date or title:
                            return title, body, date
        except Exception:
            pass
        return None, None, None

    def _extract_content_text(self) -> str:
        selectors = [
            "article p",
            "div.WYSIWYG.articlePage p",
            "[itemprop='articleBody'] p",
            ".article-page p",
            ".contentSection p",
            "section.articlePage p",
        ]
        chunks = []
        for sel in selectors:
            for p in self.driver.find_elements(By.CSS_SELECTOR, sel):
                t = p.text.strip()
                if t:
                    chunks.append(t)
            if chunks:
                break
        return "\n".join(chunks)

    # ---- landing ----
    def scroll_and_collect_links(self):
        self.logger.info("🔍 Analysis sayfası açılıyor…")
        self.driver.get(self.base_url)
        self._click_gdpr_if_any()

        self.screenshot_landing.parent.mkdir(parents=True, exist_ok=True)
        self.driver.save_screenshot(str(self.screenshot_landing))

        links, last, stagn = set(), 0, 0
        max_rounds = max(10, self.scroll_times * 3)
        for i in range(max_rounds):
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1.2)
            self.driver.execute_script("window.dispatchEvent(new Event('scroll'));")
            time.sleep(0.6)

            # load more
            try:
                more = self.driver.find_elements(By.CSS_SELECTOR, "button[data-test='load-more'], button.loadMore")
                if more:
                    more[0].click()
                    self.logger.info("🧵 Load more tıklandı")
                    time.sleep(1.0)
            except Exception:
                pass

            # analysis linkleri de çoğunlukla aynı selector
            anchors = self.driver.find_elements(By.CSS_SELECTOR, "a[data-test='article-title-link']")
            if not anchors or len(anchors) < 5:
                anchors += self.driver.find_elements(By.CSS_SELECTOR, "article a[href*='/analysis/']")

            for a in anchors:
                href = a.get_attribute("href") or ""
                if "/analysis/" in href:
                    links.add(href)

            if len(links) > last:
                self.logger.info("↪️ Scroll %d → %d link", i + 1, len(links))
                last, stagn = len(links), 0
            else:
                stagn += 1
            if stagn >= 3 and len(links) >= 10:
                self.logger.info("⏹️ Artış durdu")
                break

        out = sorted(links)
        self.logger.info("🔗 %d analysis linki bulundu.", len(out))
        return out

    # ---- detail ----
    def extract_article(self, url: str, idx: int):
        try:
            self.driver.get(url)
            WebDriverWait(self.driver, 15).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            self._click_gdpr_if_any()
            time.sleep(0.3)

            # hafif scroll
            for _ in range(2):
                self.driver.execute_script("window.scrollBy(0, window.innerHeight*0.7);")
                time.sleep(0.5)

            # title
            title = None
            for ts in ["h1", "[data-test='article-title']", "article h1", ".article-header h1"]:
                els = self.driver.find_elements(By.CSS_SELECTOR, ts)
                if els and els[0].text.strip():
                    title = els[0].text.strip()
                    break

            content = self._extract_content_text()

            publish_date = None
            for ds in ["time[datetime]", "meta[property='article:published_time']", ".contentSectionDetails time", "article time"]:
                els = self.driver.find_elements(By.CSS_SELECTOR, ds)
                if els:
                    publish_date = (els[0].get_attribute("content") or els[0].get_attribute("datetime") or els[0].text or "").strip()
                    if publish_date:
                        break

            # JSON-LD
            t2, b2, d2 = self._extract_from_jsonld()
            title = title or t2
            if (not content or len(content) < 60) and b2:
                content = b2
            publish_date = publish_date or d2

            # AMP fallback
            if not content or len(content.strip()) < 60:
                amp = self._to_amp_url(url)
                self.logger.info("🔄 AMP fallback: %s", amp)
                try:
                    self.driver.get(amp)
                    WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                    time.sleep(0.5)
                    c3 = self._extract_content_text()
                    if c3 and len(c3.strip()) >= 60:
                        content = c3
                except Exception:
                    pass

            if not publish_date:
                publish_date = "⛔ Tarih alınamadı"
            if not title:
                title = "⛔ Başlık alınamadı"
            if not content:
                content = ""

            return {"url": url, "title": title, "publish_date": publish_date, "content": content}

        except TimeoutException:
            self.logger.error("⏰ TIMEOUT: %s", url)
            return None
        except Exception as e:
            self.logger.error("❌ Çekilemedi: %s | %s", url, e)
            return None

    # ---- run ----
    def run(self):
        links = self.scroll_and_collect_links()
        data = []
        for i, link in enumerate(links):
            self.logger.info("➡️ %03d: %s", i + 1, link)
            item = self.extract_article(link, i)
            if item:
                data.append(item)
            time.sleep(0.8)

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.logger.info("💾 Kayıt: %s", self.output_path)
        self.quit()


if __name__ == "__main__":
    InvestingAnalysisScraper().run()
