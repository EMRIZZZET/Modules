"""
Komut satırı uygulaması:
- --once : bir defalık çalıştırır
- --loop : belirli aralıklarla tekrarlar (örn. --every 3h)
- --geo  : TR/US/.. override
- --keywords : farklı bir keywords.json göstermek mümkün

Kilit mekanizması ile aynı anda tek süreç çalışır (cron + manuel çakışmaz).
"""
import json, time, argparse
from pathlib import Path

from config.settings import GEO, LOCK_FILE
from utils.lock import file_lock
from utils.timeutil import parse_interval
from utils.logger import info, warn, error
from pipeline import run_pipeline

def load_keywords(path: Path) -> list:
    """
    keywords.json'ı yükler ve trimler.
    """
    arr = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(arr, list) or not arr:
        raise ValueError("keywords.json boş ya da liste değil")
    return [str(x).strip() for x in arr if str(x).strip()]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keywords", default="config/keywords.json", help="Anahtar kelime listesi JSON dosyası")
    ap.add_argument("--geo", default=GEO, help='Google Trends "geo" parametresi (örn. TR, US, ""=global)')

    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true", help="Tek sefer çalıştır")
    mode.add_argument("--loop", action="store_true", help="Sürekli döngü")

    ap.add_argument("--every", default="3h", help='Loop modunda aralık (örn. "3h", "30m", "1h30m")')

    args = ap.parse_args()

    # Kilidi al (çakışma olmasın)
    with file_lock(LOCK_FILE):
        keywords_path = Path(args.keywords)
        keywords = load_keywords(keywords_path)

        if args.once:
            # Tek sefer
            run_pipeline(keywords, args.geo)
        else:
            # Döngü modu
            interval = parse_interval(args.every)
            info("loop.start", every=args.every, seconds=interval)
            while True:
                try:
                    run_pipeline(keywords, args.geo)
                except Exception as e:
                    error("pipeline.error", err=str(e))
                time.sleep(interval)

if __name__ == "__main__":
    main()
