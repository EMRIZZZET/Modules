# deneme1.py
# -*- coding: utf-8 -*-
import os, time, json, random, tempfile, datetime, re
from typing import List, Dict, Any, Optional

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    StaleElementReferenceException, WebDriverException
)

# ===================== AYARLAR =====================
INFLUENCERS = [
    # Haber ve makro analiz odaklı
    "BitcoinMagazine",     # Sektörün en köklü haber kaynağı
    "APompliano",           # Makro analiz, BTC savunucusu
    "100trillionUSD",       # Stock-to-Flow modeli ile ünlü PlanB
    "CryptoKaleo",          # Trend bazlı tahminler
    "rektcapital",          # Teknik analiz, çizelge odaklı içerik         
    "glassnode",            # Zincir içi veri sağlayıcı
    "woonomic",             # On-chain ve piyasa verileri

    # Teknik analiz & trade sinyalleri
    "CryptoMichNL",         # Swing trade ve piyasa stratejileri
    "TheCryptoDog",         # Piyasa psikolojisi ve TA
    "Rager",                # Fiyat hareketi tahminleri
    "AltcoinSherpa",        # Eğitim ve kısa/orta vadeli analizler

    # Borsa & ekosistem
    "cz_binance",           # Binance CEO’su
    "saylor",               # Michael Saylor, kurumsal BTC savunucusu
    "balajis",              # Teknoloji & Bitcoin vizyonu
]


TWEETS_PER_USER   = 10
HEADLESS          = True      # debug için False yap
PROXY: Optional[str] = None   # "socks5://127.0.0.1:9050" veya "http://user:pass@ip:port"
VIEWPORT          = "430,860" # mobil görünüm
WAIT_BODY_SEC     = 25
SCROLL_PAUSE_MIN  = 0.8
SCROLL_PAUSE_MAX  = 1.6
SCROLL_ROUNDS_CAP = 30

# debug çıktıları
OUT_RAW_DIR   = os.path.join("data", "raw")
OUT_DEBUG_DIR = os.path.join("data", "debug")
os.makedirs(OUT_RAW_DIR, exist_ok=True)
os.makedirs(OUT_DEBUG_DIR, exist_ok=True)

SAVE_FIRST_HTML    = False  # profil açıldıktan sonra 1 defa HTML kaydı(değiştirilebilir)
SAVE_FIRST_SCREEN  = False  # profil açıldıktan sonra 1 defa PNG kaydı(değiştirilebilir)

# mobil UA havuzu
UA_POOL = [
    # Android Chrome
    "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Mobile Safari/537.36",
    # iPhone Safari (başlık)
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1",
]

# ===================== YARDIMCI =====================
def ts() -> str:
    return datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")

def make_driver(user_agent: str, proxy: Optional[str], headless: bool, user_dir: str) -> webdriver.Chrome:
    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=" + VIEWPORT)
    opts.add_argument("--lang=en-US,en;q=0.9")
    opts.add_argument(f"--user-agent={user_agent}")
    # otomasyon izlerini azalt
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)
    # her kullanıcı için ayrı profil
    opts.add_argument(f"--user-data-dir={user_dir}")

    if proxy:
        opts.add_argument(f"--proxy-server={proxy}")

    drv = webdriver.Chrome(options=opts)
    drv.set_page_load_timeout(45)
    return drv

def soft_sleep(a: float, b: float) -> None:
    time.sleep(random.uniform(a, b))

def try_dismiss_overlays(drv: webdriver.Chrome) -> None:
    # çerez / login sheet kapatma
    try:
        # cookies
        for txt in ["Accept all cookies", "Accept cookies", "Allow all", "Accept", "OK"]:
            try:
                btn = drv.find_element(
                    By.XPATH,
                    f"//span[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), '{txt.lower()}')]/ancestor::*[(self::button) or (@role='button')]"
                )
                btn.click()
                soft_sleep(0.1, 0.3)
            except NoSuchElementException:
                pass

        # login panel close (çarpı)
        try:
            close_btn = drv.find_element(By.XPATH, "//div[@role='button' and (@aria-label='Close' or .//span[text()='Close'])]")
            close_btn.click()
            soft_sleep(0.1, 0.3)
        except NoSuchElementException:
            pass

        # ESC
        drv.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        soft_sleep(0.05, 0.15)
    except Exception:
        pass

def norm_space(s: str) -> str:
    # çoklu boşluk / satır sonlarını sadeleştir
    s = re.sub(r'\s+', ' ', s or '').strip()
    return s

def extract_from_article(drv: webdriver.Chrome, art, handle_str: str) -> Dict[str, Any]:
    """Tek bir tweet <article> üzerinden veri çek."""
    # text: yalnızca tweetText div'inden innerText
    text = ""
    try:
        txt_div = art.find_element(By.CSS_SELECTOR, 'div[data-testid="tweetText"]')
        # JS ile innerText almak daha doğru
        text = drv.execute_script("return arguments[0].innerText || '';", txt_div)
        text = norm_space(text)
    except Exception:
        # fallback: tüm article metni (küçük ihtimal)
        try:
            text = norm_space(art.text)
        except Exception:
            text = ""

    # timestamp
    try:
        tnode = art.find_element(By.TAG_NAME, "time")
        timestamp = tnode.get_attribute("datetime")
    except Exception:
        timestamp = None

    # permalink (genelde time'ı saran <a>)
    permalink = None
    try:
        a = art.find_element(By.XPATH, ".//a[contains(@href,'/status/')]")
        permalink = a.get_attribute("href")
    except Exception:
        pass

    # yazar görünen ad (User-Names bölümü sık değişiyor; esnek al)
    author = None
    try:
        # mobile client'ta author adı çoğu kez article içinde ilk ltr span'larda
        cand = art.find_elements(By.XPATH, ".//div[@dir='ltr']//span")
        if cand:
            author = norm_space(cand[0].text)
    except Exception:
        pass

    return {
        "handle": handle_str if handle_str.startswith("@") else f"@{handle_str}",
        "author": author,
        "text": text,
        "permalink": permalink,
        "timestamp": timestamp,
    }

def collect_for_user(handle: str, limit: int = 10, proxy: Optional[str] = None, headless: bool = True) -> List[Dict[str, Any]]:
    url = f"https://mobile.twitter.com/{handle.lstrip('@')}"
    ua  = random.choice(UA_POOL)

    with tempfile.TemporaryDirectory(prefix=f"prof_{handle.lstrip('@')}__") as prof_dir:
        drv = make_driver(ua, proxy, headless, user_dir=prof_dir)
        try:
            drv.get(url)
            try:
                WebDriverWait(drv, WAIT_BODY_SEC).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
            except TimeoutException:
                pass

            soft_sleep(0.8, 1.5)
            try_dismiss_overlays(drv)

            if SAVE_FIRST_SCREEN:
                try:
                    drv.save_screenshot(os.path.join(OUT_DEBUG_DIR, f"{handle.lstrip('@')}_first_{ts()}.png"))
                except Exception:
                    pass
            if SAVE_FIRST_HTML:
                try:
                    open(os.path.join(OUT_DEBUG_DIR, f"{handle.lstrip('@')}_first_{ts()}.html"), "w", encoding="utf-8").write(drv.page_source or "")
                except Exception:
                    pass

            results: List[Dict[str, Any]] = []
            seen_links: set[str] = set()
            seen_texts: set[str] = set()

            last_count = -1
            idle_rounds = 0

            for _ in range(SCROLL_ROUNDS_CAP):
                articles = drv.find_elements(By.CSS_SELECTOR, "article[role='article']")
                for art in articles:
                    # tweetText içermeyen kartları at
                    try:
                        art.find_element(By.CSS_SELECTOR, 'div[data-testid="tweetText"]')
                    except (NoSuchElementException, StaleElementReferenceException):
                        continue

                    item = extract_from_article(drv, art, handle)
                    if not item.get("text"):
                        continue

                    # dedup: önce permalink, yoksa text
                    key = item.get("permalink") or item["text"]
                    if item.get("permalink"):
                        if item["permalink"] in seen_links:
                            continue
                        seen_links.add(item["permalink"])
                    else:
                        if item["text"] in seen_texts:
                            continue
                        seen_texts.add(item["text"])

                    results.append(item)
                    if len(results) >= limit:
                        return results[:limit]

                # ilerleme kontrolü
                if len(results) == last_count:
                    idle_rounds += 1
                else:
                    idle_rounds = 0
                    last_count = len(results)

                if idle_rounds >= 6:
                    break

                # doğal scroll + ufak bekleme + ara ara overlay kontrolü
                drv.execute_script("window.scrollBy(0, Math.floor(window.innerHeight*0.85));")
                soft_sleep(SCROLL_PAUSE_MIN, SCROLL_PAUSE_MAX)
                try_dismiss_overlays(drv)

            return results[:limit]

        finally:
            try:
                drv.quit()
            except Exception:
                pass

def main():
    all_rows: List[Dict[str, Any]] = []
    for h in INFLUENCERS:
        try:
            rows = collect_for_user(h, limit=TWEETS_PER_USER, proxy=PROXY, headless=HEADLESS)
            print(json.dumps({"handle": h, "collected": len(rows)}, ensure_ascii=False))
            all_rows.extend(rows)
        except WebDriverException as e:
            print(json.dumps({"handle": h, "error": f"WebDriverException: {e}"}, ensure_ascii=False))
        except Exception as e:
            print(json.dumps({"handle": h, "error": str(e)}, ensure_ascii=False))

    # JSONL kaydet
    out_path = os.path.join(OUT_RAW_DIR, f"tweets_mobile_{ts()}.jsonl")
    with open(out_path, "w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(json.dumps({"ok": True, "total": len(all_rows), "path": out_path}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()




