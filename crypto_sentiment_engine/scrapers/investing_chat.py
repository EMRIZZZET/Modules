# scrapers/investing_chat.py
# -*- coding: utf-8 -*-
"""
Investing.com Bitcoin Chat (ultra-lite)
- Verilen linki direkt açar (https://www.investing.com/crypto/bitcoin/chat)
- GDPR kabul eder
- Scroll YOK: sadece ekranda görünen ilk sayfadaki yorumlardan en fazla 10 taneyi toplar
- JSON + JSONL çıktısı
"""

import json
import time
from pathlib import Path
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

from scrapers.base_scraper import BaseScraper


class InvestingChatScraper(BaseScraper):
    def __init__(self, max_items: int = 10):
        super().__init__(name="investing_chat", headless=True)
        self.base_url = "https://www.investing.com/crypto/bitcoin/chat"
        self.output_path = Path("data/raw/investing_chat.json")
        self.screenshot_path = Path("screenshots/investing_chat_landing.png")
        self.max_items = max_items

    # ——— yardımcılar ———

    def _click_gdpr_if_any(self):
        """GDPR çerez butonunu kapat (varsa; iframe dahil)."""
        try:
            btn = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
            if btn:
                btn[0].click()
                time.sleep(0.2)
                return
            for fr in self.driver.find_elements(By.TAG_NAME, "iframe"):
                try:
                    self.driver.switch_to.frame(fr)
                    btn = self.driver.find_elements(By.ID, "onetrust-accept-btn-handler")
                    if btn:
                        btn[0].click()
                        time.sleep(0.2)
                        break
                finally:
                    self.driver.switch_to.default_content()
        except Exception:
            pass

    def _extract_first_page_js(self, limit: int):
        """
        Hızlı: DOM’u JS ile gezip ilk sayfadaki yorumlardan en fazla 'limit' kadarını döndürür.
        Tailwind sınıfları ve data-test kombinasyonuna dayanır.
        """
        js = r"""
        const rows = [];
        document.querySelectorAll("div.border-t").forEach(c => rows.push(c));
        document.querySelectorAll("ul[data-test='comments-list'] > li").forEach(c => rows.push(c));
        document.querySelectorAll("[data-test='comment']").forEach(c => rows.push(c));

        const esc = s => (s || "").replace(/\s+/g," ").trim();
        const out = [];
        for (const c of rows) {
          const userEl = c.querySelector("button.flex.hover\\:text-link,[data-test='comment-username'],.username,.userName,.nickName,[data-test='author-name']");
          const textEl = c.querySelector("div.break-words,[data-test='comment-text'],.commentText,.text,.content,p");
          const timeEl = c.querySelector("time[datetime],[data-test='comment-time'],[data-test='timestamp'],.time,.date,.text-xs");
          const likesEl= c.querySelector("[data-test='comment-likes'],[data-test='likes'],.likeCount,.likes");

          const user = esc(userEl ? (userEl.textContent||userEl.innerText) : "");
          const text = esc(textEl ? (textEl.textContent||textEl.innerText) : "");
          let timeStr=""; if (timeEl) timeStr = esc(timeEl.getAttribute("datetime") || timeEl.getAttribute("title") || timeEl.textContent || timeEl.innerText);
          const likes = esc(likesEl ? (likesEl.textContent||likesEl.innerText) : "");

          if (text) out.push({user, text, time: timeStr, likes});
          if (out.length >= arguments[0]) break;
        }
        return out;
        """
        try:
            data = self.driver.execute_script(js, limit)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _dedupe_and_clip(self, items, limit: int):
        """(user,text) anahtarına göre tekrarları at ve 'limit'e kırp."""
        seen, out = set(), []
        for m in items:
            t = (m.get("text") or "").strip()
            u = (m.get("user") or "").strip().lower()
            if not t:
                continue
            key = (u, t)
            if key in seen:
                continue
            seen.add(key)
            out.append(m)
            if len(out) >= limit:
                break
        return out

    # ——— ana akış ———

    def run(self):
        self.logger.info("💬 Chat (ultra-lite) başlıyor…")
        # Sayfayı aç
        try:
            self.driver.set_page_load_timeout(25)
            self.driver.get(self.base_url)
        except Exception:
            # bir şey olursa yüklemeyi kes
            try:
                self.driver.execute_cdp_cmd("Page.stopLoading", {})
            except Exception:
                pass

        # body bekle + GDPR
        try:
            WebDriverWait(self.driver, self.timeout).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        except TimeoutException:
            self.logger.warning("⏳ Body geç geldi, yine de devam ediyorum.")
        time.sleep(0.6)
        self._click_gdpr_if_any()

        # ekran görüntüsü
        self.screenshot_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.driver.save_screenshot(str(self.screenshot_path))
            self.logger.info("📸 SS: %s", self.screenshot_path)
        except Exception:
            pass

        # yorumları çek (ilk sayfa, max 10)
        items = self._extract_first_page_js(self.max_items)
        items = self._dedupe_and_clip(items, self.max_items)

        # kaydet
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        with open(self.output_path.with_suffix(".jsonl"), "w", encoding="utf-8") as f:
            for r in items:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        self.logger.info("💾 İlk sayfa yorumlar yazıldı: %s (toplam %d)", self.output_path, len(items))
        self.quit()


if __name__ == "__main__":
    InvestingChatScraper().run()
