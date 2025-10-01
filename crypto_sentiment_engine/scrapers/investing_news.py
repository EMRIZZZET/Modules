# scrapers/investing_news.py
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


class InvestingNewsScraper(BaseScraper):
    def __init__(self):
        super().__init__(name="investing_news", headless=True)
        self.base_url = "https://www.investing.com/crypto/bitcoin/news"
        self.output_path = Path("data/raw/investing_news.json")
        self.screenshot_path = Path("screenshots/investing_news_landing.png")
        self.scroll_times = 4

    # -----------------------------
    # GDPR (iframe olasılığı dahil)
    # -----------------------------
    def _click_gdpr_if_any(self):
        try:
            # Direkt
            btns = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
            if btns:
                btns[0].click()
                self.logger.info("✅ GDPR çerezi kabul edildi (direct).")
                time.sleep(0.2)
                return
            # Iframe dene
            iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
            for fr in iframes:
                try:
                    self.driver.switch_to.frame(fr)
                    btns = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
                    if btns:
                        btns[0].click()
                        self.logger.info("✅ GDPR çerezi kabul edildi (iframe).")
                        time.sleep(0.2)
                        break
                finally:
                    self.driver.switch_to.default_content()
        except Exception:
            pass

    # -----------------------------
    # AMP URL üret (query'ye ?amp ekle)
    # -----------------------------
    def _to_amp_url(self, url: str) -> str:
        """
        Basit AMP fallback: ?amp parametresi ekle.
        Investing'de çoğu içerik AMP'de düz HTML oluyor.
        """
        pr = urlparse(url)
        q = dict(parse_qsl(pr.query))
        q["amp"] = ""  # ?amp
        new_query = urlencode(q, doseq=True)
        return urlunparse(pr._replace(query=new_query))

    # -----------------------------
    # JSON-LD içinden içerik/tarih çek
    # -----------------------------
    def _extract_from_jsonld(self) -> tuple[str | None, str | None]:
        """
        <script type="application/ld+json"> bloklarındaki Article/NewsArticle
        verilerinden articleBody ve datePublished çekmeye çalış.
        """
        try:
            scripts = self.driver.find_elements(By.CSS_SELECTOR, "script[type='application/ld+json']")
            for s in scripts:
                txt = s.get_attribute("innerText") or s.get_attribute("textContent") or ""
                if not txt.strip():
                    continue
                try:
                    data = json.loads(txt)
                except Exception:
                    continue

                # Bazı sayfalarda ld+json tek obje, bazılarında list
                candidates = data if isinstance(data, list) else [data]
                for obj in candidates:
                    t = (obj.get("@type") or "").lower()
                    if "article" in t:  # Article, NewsArticle vs.
                        body = obj.get("articleBody") or obj.get("description")
                        date = obj.get("datePublished") or obj.get("dateCreated")
                        if body and isinstance(body, str):
                            body = body.strip()
                        if date and isinstance(date, str):
                            date = date.strip()
                        if (body and len(body) > 30) or date:
                            return body, date
        except Exception:
            pass
        return None, None

    # -----------------------------
    # DOM'dan içerik paragrafları topla
    # -----------------------------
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
            ps = self.driver.find_elements(By.CSS_SELECTOR, sel)
            for p in ps:
                t = p.text.strip()
                if t:
                    chunks.append(t)
            if chunks:
                break
        return "\n".join(chunks)

    # -----------------------------
    # Landing: Scroll + link toplama
    # -----------------------------
    def scroll_and_collect_links(self):
        self.logger.info("🔍 Sayfa açılıyor ve scroll yapılıyor...")
        self.driver.get(self.base_url)
        self._click_gdpr_if_any()

        self.screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        self.driver.save_screenshot(str(self.screenshot_path))
        self.logger.info("📸 Ekran görüntüsü alındı: %s", self.screenshot_path)

        links_set, last_count, stagn = set(), 0, 0
        max_rounds = max(10, self.scroll_times * 3)

        for i in range(max_rounds):
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1.2)
            self.driver.execute_script("window.dispatchEvent(new Event('scroll'));")
            time.sleep(0.6)

            # Olası "Load more"
            try:
                more = self.driver.find_elements(By.CSS_SELECTOR, "button[data-test='load-more'], button.loadMore")
                if more:
                    more[0].click()
                    self.logger.info("🧵 'Load more' tıklandı.")
                    time.sleep(1.2)
            except Exception:
                pass

            anchors = self.driver.find_elements(By.CSS_SELECTOR, "a[data-test='article-title-link']")
            if not anchors or len(anchors) < 5:
                anchors += self.driver.find_elements(By.CSS_SELECTOR, "article a[href*='/news/'], .js-article-item a[href*='/news/']")

            for a in anchors:
                href = a.get_attribute("href")
                if href and "/news/" in href:
                    links_set.add(href)

            if len(links_set) > last_count:
                self.logger.info("↪️ Scroll %d → %d link", i + 1, len(links_set))
                last_count, stagn = len(links_set), 0
            else:
                stagn += 1

            if stagn >= 3 and len(links_set) >= 10:
                self.logger.info("⏹️ Artış durdu, yeterli link var (%d).", len(links_set))
                break

        links = sorted(links_set)
        self.logger.info("🔗 %d makale linki bulundu.", len(links))

        if not links:
            dbg_html = Path("logs/html_errors/landing_empty.html")
            dbg_html.parent.mkdir(parents=True, exist_ok=True)
            dbg_html.write_text(self.driver.page_source, encoding="utf-8")
            self.driver.save_screenshot("screenshots/errors/landing_empty.png")
            self.logger.warning("⚠️ Link bulunamadı, HTML dump alındı: %s", dbg_html)

        return links

    # -----------------------------
    # Detay sayfası: çok katmanlı çekim
    # -----------------------------
    def extract_article(self, url, idx):
        try:
            # 1) Normal sayfa
            self.driver.get(url)
            WebDriverWait(self.driver, 15).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            self._click_gdpr_if_any()
            time.sleep(0.3)

            # Paywall/overlay olasılığına karşı küçük scroll'lar
            for _ in range(2):
                self.driver.execute_script("window.scrollBy(0, window.innerHeight * 0.7);")
                time.sleep(0.6)

            # Debug SS
            ss_path = Path(f"screenshots/articles/{idx:03}.png")
            ss_path.parent.mkdir(parents=True, exist_ok=True)
            self.driver.save_screenshot(str(ss_path))
            self.logger.info("📸 SS: %s", ss_path)

            # Başlık (fallback’li)
            title = "⛔ Başlık alınamadı"
            for ts in ["h1", "[data-test='article-title']", "article h1", ".article-header h1"]:
                el = self.driver.find_elements(By.CSS_SELECTOR, ts)
                if el and el[0].text.strip():
                    title = el[0].text.strip()
                    break

            # DOM içerik
            content = self._extract_content_text()

            # Yayın tarihi (DOM tarafı)
            publish_date = None
            for ds in [
                "time[datetime]",
                "[data-test='article-publish-date']",
                "meta[property='article:published_time']",
                ".contentSectionDetails time",
                "article time",
            ]:
                els = self.driver.find_elements(By.CSS_SELECTOR, ds)
                if els:
                    txt = (els[0].get_attribute("content") or els[0].get_attribute("datetime") or els[0].text or "").strip()
                    if txt:
                        publish_date = txt
                        break

            # JSON-LD fallback (articleBody & datePublished)
            if (not content or len(content) < 30) or (not publish_date):
                body_ld, date_ld = self._extract_from_jsonld()
                if body_ld and len(body_ld) > 30 and (not content or len(content) < 30):
                    content = body_ld
                if date_ld and not publish_date:
                    publish_date = date_ld

            # AMP fallback (hala boşsa)
            if not content or len(content.strip()) < 30:
                amp_url = self._to_amp_url(url)
                try:
                    self.logger.info("🔄 AMP fallback deneniyor: %s", amp_url)
                    self.driver.get(amp_url)
                    WebDriverWait(self.driver, 10).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                    time.sleep(0.5)
                    # AMP sayfalarda çoğu zaman düz article p’leri oluyor
                    content_amp = self._extract_content_text()
                    if content_amp and len(content_amp.strip()) > 30:
                        content = content_amp
                        # AMP’de tarih yine JSON-LD’de olabilir
                        if not publish_date:
                            _, date_ld2 = self._extract_from_jsonld()
                            if date_ld2:
                                publish_date = date_ld2
                except Exception:
                    pass
                finally:
                    # Orijinale dönmek şart değil; içerik alındıysa yeter
                    pass

            # Yayın tarihi hala yoksa logla
            if not publish_date:
                self.logger.warning("❗ Yayın tarihi boş: %s", url)
                publish_date = "⛔ Tarih alınamadı"

            # İçerik kısa ise debug dökümleri
            if not content or len(content.strip()) < 30:
                self.logger.warning("❗ İçerik çok kısa (%d karakter): %s", len(content or ""), url)
                html_path = Path(f"logs/html_errors/{idx:03}.html")
                html_path.parent.mkdir(parents=True, exist_ok=True)
                html_path.write_text(self.driver.page_source, encoding="utf-8")
                self.driver.save_screenshot(f"screenshots/errors/{idx:03}.png")

            return {
                "url": url,
                "title": title,
                "publish_date": publish_date,
                "content": content or "",
                "comments": [],  # yorumlar dinamik/kapalı olabiliyor; istersen sonra ekleriz
            }

        except TimeoutException:
            self.logger.error("⏰ TIMEOUT: %s", url)
            self.driver.save_screenshot(f"screenshots/errors/timeout_{idx:03}.png")
            return None

        except Exception as e:
            self.logger.error("❌ Haber çekilemedi: %s | Hata: %s", url, e)
            self.driver.save_screenshot(f"screenshots/errors/error_{idx:03}.png")
            err_html = Path(f"logs/html_errors/error_{idx:03}.html")
            err_html.parent.mkdir(parents=True, exist_ok=True)
            err_html.write_text(self.driver.page_source, encoding="utf-8")
            return None

    # -----------------------------
    # Ana akış
    # -----------------------------
    def run(self):
        links = self.scroll_and_collect_links()
        data = []

        for idx, link in enumerate(links):
            # (İsteğe bağlı) Basit filtre: press-releases ve sec-filings çoğu zaman ilgisiz
            # if any(x in link for x in ("/press-releases/", "/sec-filings/")):
            #     continue
            self.logger.info("➡️ %03d: %s", idx + 1, link)
            article = self.extract_article(link, idx)
            if article:
                data.append(article)
            time.sleep(0.8)

        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        with self.output_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        self.logger.info("💾 Kayıt tamamlandı: %s", self.output_path)
        self.quit()


# ✅ CLI
if __name__ == "__main__":
    InvestingNewsScraper().run()
