# scrapers/investing_technical.py
# -*- coding: utf-8 -*-
"""
Investing.com Bitcoin Technical Analysis scraper
- Desktop UA (CDP) override (bloklara daha dayanıklı)
- GDPR kabulü
- Summary / Moving Averages / Technical Indicators -> "Strong Buy/Buy/Neutral/Sell/Strong Sell"
- (Besteffort) Buy/Sell sayıları
- (Besteffort) timeframe rozetleri: Hourly/Daily/Weekly/Monthly/...
- Çıktı: data/raw/investing_technical.json
"""

import json
import time
import random
from datetime import datetime, timezone
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from scrapers.base_scraper import BaseScraper


DESKTOP_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
]


class InvestingTechnicalScraper(BaseScraper):
    def __init__(self):
        super().__init__(name="investing_technical", headless=True)
        self.base_url = "https://www.investing.com/crypto/bitcoin/technical"
        self.output_path = Path("data/raw/investing_technical.json")
        self.screenshot_path = Path("screenshots/investing_technical_landing.png")
        self._force_desktop_ua()

    # ---------- UA ----------
    def _force_desktop_ua(self):
        """Headless + desktop UA (CF/overlay'lere karşı daha stabil)."""
        try:
            ua = random.choice(DESKTOP_USER_AGENTS)
            self.driver.execute_cdp_cmd(
                "Network.setUserAgentOverride",
                {"userAgent": ua, "acceptLanguage": "en-US,en;q=0.9,tr-TR;q=0.8", "platform": "Windows"},
            )
            self.driver.set_window_size(1366, 896)
            self.logger.info("🖥️ Desktop UA aktif: %s", ua)
        except Exception as e:
            self.logger.warning("UA override başarısız: %s", e)

    # ---------- GDPR ----------
    def _click_gdpr_if_any(self):
        """GDPR çerez butonunu kapat (iframe dahil)."""
        try:
            btns = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
            if btns:
                btns[0].click()
                time.sleep(0.2)
                return
            for fr in self.driver.find_elements(By.TAG_NAME, "iframe"):
                try:
                    self.driver.switch_to.frame(fr)
                    btns = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
                    if btns:
                        btns[0].click()
                        time.sleep(0.2)
                        break
                finally:
                    self.driver.switch_to.default_content()
        except Exception:
            pass

    # ---------- ÇEKİRDEK: JS ile metinleri yakala ----------
    def _extract_all_js(self):
        """
        DOM'u JS ile gezip:
        - summary, moving_averages(summary/buy/sell), technical_indicators(summary/buy/sell)
        - timeframes (besteffort)
        döndürür.
        """
        js = r"""
        const STATUSES = ["Strong Buy","Buy","Neutral","Sell","Strong Sell"];
        const TF_NAMES = ["1 Min","5 Min","15 Minutes","30 Min","Hourly","5 Hours","Daily","Weekly","Monthly"];

        const t = (el) => (el?.textContent || "").replace(/\s+/g, " ").trim();
        const findByText = (needleUpper) => {
          // Büyük/küçük harf normalize ederek metin içeren ilk düğümü bul
          const xp = document.evaluate(
            "//*[contains(translate(normalize-space(.),'abcdefghijklmnopqrstuvwxyz','ABCDEFGHIJKLMNOPQRSTUVWXYZ'), '" + needleUpper + "')]",
            document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null
          );
          if (xp.snapshotLength > 0) return xp.snapshotItem(0);
          return null;
        };
        const findStatusNearby = (start) => {
          // start ve en fazla 3 atasında STATUSES metni arar
          let node = start;
          for (let depth = 0; depth < 4 && node; depth++) {
            const all = node.querySelectorAll("*");
            for (const el of all) {
              const tt = t(el);
              if (STATUSES.includes(tt)) return tt;
            }
            node = node.parentElement;
          }
          return "";
        };

        const res = { summary: "", moving_averages: {summary:"", buy:null, sell:null}, technical_indicators: {summary:"", buy:null, sell:null}, timeframes: {} };

        // ---- Summary ----
        // 1) "Summary:" satırından direkt çekmeyi dene
        const sumRow = document.evaluate("//*[contains(., 'Summary:')]", document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue;
        if (sumRow) {
          const m = t(sumRow).match(/Summary:\s*(Strong Buy|Buy|Neutral|Sell|Strong Sell)/i);
          if (m) res.summary = m[1].replace(/\b\w/g, c => c.toUpperCase());
        }
        // 2) olmadıysa "Summary" başlığının yakınından bul
        if (!res.summary) {
          const sumHead = findByText("SUMMARY");
          if (sumHead) res.summary = findStatusNearby(sumHead) || "";
        }

        // ---- Bölüm çıkarıcı ----
        function extractSection(labelUpper) {
          const out = {summary:"", buy:null, sell:null};
          const head = findByText(labelUpper);
          if (!head) return out;
          out.summary = findStatusNearby(head) || "";
          // Buy/Sell sayılarını en yakındaki üst kutunun metninden al
          let p = head;
          for (let i = 0; i < 4 && p; i++) {
            const tt = t(p);
            let mb = tt.match(/Buy[^0-9]*([0-9]+)/i);
            let ms = tt.match(/Sell[^0-9]*([0-9]+)/i);
            if (mb || ms) {
              out.buy = mb ? parseInt(mb[1], 10) : null;
              out.sell = ms ? parseInt(ms[1], 10) : null;
              break;
            }
            p = p.parentElement;
          }
          return out;
        }

        res.moving_averages      = extractSection("MOVING AVERAGES");
        res.technical_indicators = extractSection("TECHNICAL INDICATORS");

        // ---- Timeframes (besteffort) ----
        for (const name of TF_NAMES) {
          const el = findByText(name.toUpperCase());
          if (!el) continue;
          const st = findStatusNearby(el);
          if (st) res.timeframes[name] = st;
        }

        return res;
        """
        try:
            return self.driver.execute_script(js)
        except Exception as e:
            self.logger.warning("JS extraction hata: %s", e)
            return {}

    # ---------- Run ----------
    def run(self):
        self.logger.info("📊 Technical Analysis başlıyor…")
        # Sayfayı aç
        try:
            self.driver.set_page_load_timeout(25)
            self.driver.get(self.base_url)
        except Exception:
            try:
                self.driver.execute_cdp_cmd("Page.stopLoading", {})
            except Exception:
                pass

        # Body + GDPR
        try:
            WebDriverWait(self.driver, self.timeout).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        except TimeoutException:
            self.logger.warning("⏳ Body geç geldi, yine de devam.")
        time.sleep(0.6)
        self._click_gdpr_if_any()

        # Küçük scroll tetik (lazy içerikler için)
        try:
            self.driver.execute_script("window.scrollTo(0, 250);")
            time.sleep(0.5)
        except Exception:
            pass

        # SS
        self.screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.driver.save_screenshot(str(self.screenshot_path))
            self.logger.info("📸 SS: %s", self.screenshot_path)
        except Exception:
            pass

        # Veriyi çek
        data = self._extract_all_js()
        # metadata
        out = {
            "url": self.base_url,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            **data
        }

        # Kaydet
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        self.logger.info("💾 Teknik özet yazıldı: %s", self.output_path)

        self.quit()


if __name__ == "__main__":
    InvestingTechnicalScraper().run()
