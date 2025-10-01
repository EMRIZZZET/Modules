from __future__ import annotations
from pathlib import Path
from typing import Iterable, Optional
import time
import json
import logging
import random
import traceback

from bs4 import BeautifulSoup

# Selenium imports
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException

# Try to use webdriver-manager for portability
try:
    from webdriver_manager.chrome import ChromeDriverManager  # type: ignore
    USE_WDM = True
except Exception:
    USE_WDM = False

UA_LIST = [
    # Desktop
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    # Mobile
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
]

def _setup_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        ch = logging.StreamHandler()
        ch.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(ch)
    return logger

class BaseScraper:
    """
    Common Selenium scaffolding with helpful utilities:
    - random UA
    - headless mode
    - scroll helper
    - safe dumps (html + screenshot) to data/debug/{name}
    - JSONL writer to data/raw
    """
    def __init__(self, name: str, headless: bool = True, timeout: int = 20):
        self.name = name
        self.timeout = timeout
        self.logger = _setup_logger(name)
        self.debug_dir = Path("data/debug") / name
        self.debug_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = Path("data/raw")
        self.output_dir.mkdir(parents=True, exist_ok=True)

        opts = Options()
        if headless:
            # Use "new" headless if available
            try:
                opts.add_argument("--headless=new")
            except Exception:
                opts.add_argument("--headless")
        opts.add_argument("--disable-gpu")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument(f"--user-agent={random.choice(UA_LIST)}")
        opts.add_argument("--window-size=1200,1600")

        try:
            if USE_WDM:
                service = Service(ChromeDriverManager().install())
                self.driver = webdriver.Chrome(service=service, options=opts)
            else:
                self.driver = webdriver.Chrome(options=opts)
        except WebDriverException as e:
            self.logger.error("Chrome driver couldn't start. Ensure Chrome/driver are installed. Err=%s", e)
            raise

        self.wait = WebDriverWait(self.driver, timeout=self.timeout)

    # ── Helpers ──────────────────────────────────────────────────────────────
    def save_dump(self, label: str):
        label = label.replace("/", "_")
        html_path = self.debug_dir / f"{label}.html"
        png_path = self.debug_dir / f"{label}.png"
        try:
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(self.driver.page_source)
            self.driver.save_screenshot(str(png_path))
            self.logger.info("Dump saved: %s, %s", html_path, png_path)
        except Exception as e:
            self.logger.warning("Dump failed: %s", e)

    def safe_get(self, url: str, sleep: float = 1.0):
        self.logger.info("GET %s", url)
        self.driver.get(url)
        time.sleep(sleep)

    def scroll_y(self, times: int = 5, sleep: float = 0.8):
        for _ in range(times):
            try:
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(sleep)
            except Exception:
                break

    def find_all(self, css: str):
        try:
            self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, css)))
        except TimeoutException:
            self.logger.warning("Selector timeout: %s", css)
            return []
        return self.driver.find_elements(By.CSS_SELECTOR, css)

    def soup(self) -> BeautifulSoup:
        return BeautifulSoup(self.driver.page_source, "lxml")

    def close(self):
        try:
            self.driver.quit()
        except Exception:
            pass

    # Write JSONL
    def write_jsonl(self, path: Path, items: Iterable[dict]):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        self.logger.info("%s -> %s", self.name, path)
