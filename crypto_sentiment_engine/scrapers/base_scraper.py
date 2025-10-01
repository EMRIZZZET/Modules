# scrapers/base_scraper.py
# -*- coding: utf-8 -*-

import logging
import time
import json
import random
import re
import subprocess
from pathlib import Path
from typing import Optional

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
import undetected_chromedriver as uc

# ------------------------------------------------------------
# Mobil user-agent listesi (çeşitlilik bot korumalarını yumuşatır)
# ------------------------------------------------------------
MOBILE_USER_AGENTS = [
    "Mozilla/5.0 (Linux; Android 10; Pixel 3 XL) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 11; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 10; SM-A107F) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.5790.170 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 12; SM-A226B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 9; Mi A2) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/117.0.0.0 Mobile/15E148 Safari/604.1",
]


class BaseScraper:
    """
    Ortak Selenium/UC kurulumunu yapan temel sınıf.
    - UC (undetected_chromedriver) driver sürümünü Chrome major versiyonuna eşler.
    - Headless mod, gizlilik ve stabilite flag'leri içerir.
    """

    def __init__(self, name: str = "scraper", headless: bool = True, timeout: int = 20):
        self.name = name
        self.timeout = timeout
        self.logger = self._setup_logger()
        self.driver = self._setup_driver(headless)
        self.screenshot_error_dir = Path("screenshots/errors")
        self.screenshot_error_dir.mkdir(parents=True, exist_ok=True)

    # ----------------------------
    # Logging
    # ----------------------------
    def _setup_logger(self) -> logging.Logger:
        logger = logging.getLogger(self.name)
        logger.setLevel(logging.INFO)

        # Aynı handler iki kez eklenmesin
        if logger.hasHandlers():
            return logger

        fmt = logging.Formatter("%(asctime)s - [%(levelname)s] %(message)s")

        Path("logs").mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(f"logs/{self.name}.log", encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)

        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        logger.addHandler(sh)

        return logger

    # ----------------------------
    # Chrome/Chromium tespiti
    # ----------------------------
    def _detect_chrome_binary(self) -> Optional[str]:
        """
        Sunucudaki Chrome/Chromium binary yolunu bul.
        Öncelik: google-chrome > google-chrome-stable > chromium > chromium-browser
        """
        candidates = [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
        ]
        for bin_path in candidates:
            try:
                out = subprocess.run([bin_path, "--version"], capture_output=True, text=True)
                if out.returncode == 0 and out.stdout.strip():
                    return bin_path
            except FileNotFoundError:
                continue
        return None

    def _detect_chrome_major(self, binary: str) -> Optional[int]:
        """
        'Google Chrome 139.0.7258.66' gibi çıktılardan major (139) sayısını çek.
        """
        try:
            out = subprocess.run([binary, "--version"], capture_output=True, text=True)
            m = re.search(r"(\d+)\.", out.stdout)
            return int(m.group(1)) if m else None
        except Exception:
            return None

    # ----------------------------
    # UC Driver kurulumu
    # ----------------------------
    def _setup_driver(self, headless: bool = True):
        user_agent = random.choice(MOBILE_USER_AGENTS)
        self.logger.info("📱 Seçilen mobil UA: %s", user_agent)

        options = uc.ChromeOptions()
        # Daha hızlı (ve takılmasız) yükleme: DOM hazır olduğunda devam et
        options.page_load_strategy = "eager"

        # Stabilite ve gizlilik ayarları
        options.add_argument(f"--user-agent={user_agent}")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1366,896")
        options.add_argument("--lang=tr-TR,tr")
        # Headless'ta arka plan throttle'larını azalt
        options.add_argument("--disable-background-timer-throttling")
        options.add_argument("--disable-backgrounding-occluded-windows")
        options.add_argument("--disable-renderer-backgrounding")

        if headless:
            # Modern headless
            options.add_argument("--headless=new")

        self.logger.info("🔧 WebDriver başlatılıyor (headless=%s)...", headless)

        # Chrome/Chromium yolunu ve major versiyonu bul
        chrome_binary = self._detect_chrome_binary()
        if not chrome_binary:
            raise RuntimeError("Chrome/Chromium bulunamadı. Lütfen google-chrome veya chromium kurun.")

        major_ver = self._detect_chrome_major(chrome_binary)
        self.logger.info("🧭 Tespit edilen tarayıcı: %s | major=%s", chrome_binary, major_ver)

        # ÖNEMLİ: Service/sabit chromedriver YOK! UC kendi driver'ını indirip eşleyecek.
        # version_main ile tarayıcı major’a uyduruyoruz => mismatch hataları biter.
        driver = uc.Chrome(
            options=options,
            browser_executable_path=chrome_binary,
            version_main=major_ver,   # Örn: 139 ya da 140
            use_subprocess=True,      # izole alt-proses: bağlantı hatalarını azaltır
            enable_cdp_events=False
        )

        # Basit stealth (webdriver bayrağını kapat)
        try:
            driver.execute_cdp_cmd(
                "Page.addScriptToEvaluateOnNewDocument",
                {"source": "Object.defineProperty(navigator, 'webdriver', { get: () => undefined });"},
            )
        except Exception:
            pass

        return driver

    # ----------------------------
    # Yardımcılar
    # ----------------------------
    def _safe_name(self, url: str) -> str:
        """Ekran görüntüsü/dosya adı için güvenli kısa bir isim."""
        name = url.split("/")[-1][:80]
        return name.replace("?", "_").replace("=", "_").replace("&", "_").replace(":", "_")

    def get_html(self, url: str) -> Optional[str]:
        """
        Verilen URL'i yükler, body görününce kaynak döner.
        Başarısızlıkta hata SS alır ve None döner.
        """
        try:
            # Bazı sitelerde çok uzun bekleme zararlı olabilir
            self.driver.set_page_load_timeout(30)
            self.driver.get(url)

            WebDriverWait(self.driver, self.timeout).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )

            self.logger.info("✅ Sayfa yüklendi: %s", url)
            time.sleep(1.2)  # lazy-load içeriğine küçük şans ver

            # Otomatik ekran görüntüsü
            ss_path = self.screenshot_error_dir / f"ok_{self._safe_name(url)}.png"
            self.driver.save_screenshot(str(ss_path))
            self.logger.info("📸 SS alındı: %s", ss_path)

            return self.driver.page_source

        except TimeoutException:
            self.logger.error("❌ Zaman aşımı! Sayfa yüklenemedi: %s", url)
            self._take_error_screenshot("timeout", url)
            return None

        except Exception as e:
            self.logger.error("🚨 Sayfa yüklenirken hata: %s", e)
            self._take_error_screenshot("crash", url)
            return None

    def _take_error_screenshot(self, tag: str, url: str):
        """Hata durumunda debug amaçlı ekran görüntüsü al."""
        try:
            ss_path = self.screenshot_error_dir / f"{tag}_{self._safe_name(url)}.png"
            self.driver.save_screenshot(str(ss_path))
            self.logger.warning("📸 Hata SS alındı: %s", ss_path)
        except Exception as e:
            self.logger.error("🚫 Hata SS alınamadı: %s", e)

    def load_cookies(self, cookies_path: str, url: str):
        """
        JSON formatlı cookie dosyasını yükler ve sayfayı yeniler.
        Cookie alanları: name, value, domain, path, secure, httpOnly, sameSite, expirationDate
        """
        cookies_file = Path(cookies_path)
        if not cookies_file.exists():
            self.logger.warning("⚠️ Cookie dosyası yok: %s", cookies_path)
            return

        self.driver.get(url)
        time.sleep(2)

        try:
            cookies = json.loads(cookies_file.read_text(encoding="utf-8"))
        except Exception as e:
            self.logger.error("❌ Cookie dosyası okunamadı: %s", e)
            return

        for cookie in cookies:
            try:
                self.driver.add_cookie({
                    "name": cookie["name"],
                    "value": cookie["value"],
                    "domain": cookie.get("domain", ".investing.com"),
                    "path": cookie.get("path", "/"),
                    "secure": cookie.get("secure", False),
                    "httpOnly": cookie.get("httpOnly", False),
                    "sameSite": cookie.get("sameSite", "Lax"),
                    "expiry": int(cookie["expirationDate"]) if "expirationDate" in cookie else None
                })
            except Exception as e:
                self.logger.warning("⛔ Cookie eklenemedi (%s): %s", cookie.get("name"), e)

        self.driver.refresh()
        self.logger.info("🍪 Cookie'ler yüklendi ve sayfa yenilendi.")

    def quit(self):
        """WebDriver oturumunu kapat."""
        try:
            self.driver.quit()
        finally:
            self.logger.info("🧹 WebDriver kapatıldı.")
