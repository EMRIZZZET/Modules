# runner/job_runner.py
# -*- coding: utf-8 -*-
"""
Tüm scraper'ları SIRAYLA (tek tek) koşturur.
Özellikler:
- Retry (--retries K) + timeout (--timeout S)
- Sadece seçilen/atlanacak task'lar (--only / --skip)
- Task'lar arasında bekleme (--gap S) [varsayılan: 2s]
- Bittiğinde (opsiyonel) skorlama (--with-score) -> runner/score_all.py varsa çalıştırır
- Basit health check (çıktı dosyası var mı, kaç kayıt?)

Kullanım:
  python3 -m runner.job_runner
  python3 -m runner.job_runner --retries 1 --timeout 300 --gap 2
  python3 -m runner.job_runner --only investing_news,investing_chat
  python3 -m runner.job_runner --skip tradingview
  python3 -m runner.job_runner --with-score
"""

import argparse
import json
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
RUN_LOG = LOG_DIR / "runner.log"

# ---------- Task tanımları ----------
# cmd -> beklenen çıktı dosyası -> modül dosyası
CANDIDATE_TASKS = {
    "investing_news": {
        "cmd": "python3 -m scrapers.investing_news",
        "outfile": ROOT / "data/raw/investing_news.json",
        "module": ROOT / "scrapers/investing_news.py",
    },
    "investing_chat": {
        "cmd": "python3 -m scrapers.investing_chat",
        "outfile": ROOT / "data/raw/investing_chat.json",
        "module": ROOT / "scrapers/investing_chat.py",
    },
    "investing_technical": {
        "cmd": "python3 -m scrapers.investing_technical",
        "outfile": ROOT / "data/raw/investing_technical.json",
        "module": ROOT / "scrapers/investing_technical.py",
    },
    "investing_analysis": {
        "cmd": "python3 -m scrapers.investing_analysis",
        "outfile": ROOT / "data/raw/investing_analysis.json",
        "module": ROOT / "scrapers/investing_analysis.py",
    },
    # TradingView ideas senin projende scrapers/tradingview.py'de
    "tradingview": {
        "cmd": "python3 -m scrapers.tradingview",
        # Health check düzeltildi: bu scraper tradingview_ideas.json yazıyor
        "outfile": ROOT / "data/raw/tradingview_ideas.json",
        "module": ROOT / "scrapers/tradingview.py",
    },
    # İleride ayrı dosya olarak eklersen açarsın:
    # "tradingview_ideas": {
    #     "cmd": "python3 -m scrapers.tradingview_ideas",
    #     "outfile": ROOT / "data/raw/tradingview_ideas.json",
    #     "module": ROOT / "scrapers/tradingview_ideas.py",
    # },
}

_lock = threading.Lock()
def log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts} | {msg}"
    with _lock:
        print(line, flush=True)
        try:
            with RUN_LOG.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

def run_cmd(cmd: str, timeout: int) -> int:
    """Komutu çalıştır, stdout'u anlık yansıt, timeout uygula (seri çalışır)."""
    log(f"RUN ▶ {cmd}")
    try:
        proc = subprocess.Popen(
            shlex.split(cmd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            cwd=str(ROOT),
        )
        start = time.time()
        while True:
            if timeout and (time.time() - start) > timeout:
                proc.kill()
                log(f"TIMEOUT ⏰ {cmd}")
                return 124
            line = proc.stdout.readline()
            if not line:
                break
            with _lock:
                sys.stdout.write(line)
                sys.stdout.flush()
        proc.wait()
        rc = proc.returncode
        if rc == 0:
            log(f"DONE ✓ {cmd}")
        else:
            log(f"FAIL ✗ ({rc}) {cmd}")
        return rc
    except Exception as e:
        log(f"ERR  ⚠️ {cmd} -> {e}")
        return 1

def run_with_retry(name: str, cmd: str, retries: int, timeout: int, backoff: float):
    """Tek task'ı retry ile (seri) çalıştır."""
    attempts = retries + 1
    for i in range(1, attempts + 1):
        rc = run_cmd(cmd, timeout)
        if rc == 0:
            return (name, True, rc, i)
        if i < attempts:
            sleep_s = max(0.0, backoff) * i
            log(f"RETRY 🔁 {name} (attempt {i+1}/{attempts}) {sleep_s:.1f}s sonra")
            time.sleep(sleep_s)
    return (name, False, rc, attempts)

def _detect_available_tasks():
    """Gerçekten var olan modüllere göre listeyi filtrele."""
    tasks = {}
    for name, meta in CANDIDATE_TASKS.items():
        if meta["module"].exists():
            tasks[name] = meta
        else:
            log(f"SKIP (module yok): {name} -> {meta['module']}")
    return tasks

def _post_health(name: str, outfile: Path):
    """Basit health-check: dosya var mı, kaç kayıt?"""
    info = {"exists": outfile.exists(), "count": None, "size": None}
    if outfile.exists():
        info["size"] = outfile.stat().st_size
        try:
            data = json.loads(outfile.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "items" in data:
                info["count"] = len(data.get("items") or [])
            elif isinstance(data, list):
                info["count"] = len(data)
        except Exception:
            pass
    log(f"HEALTH • {name} → {outfile} | {info}")
    return info

def main():
    ap = argparse.ArgumentParser(description="Serial (tek tek) scraper runner")
    ap.add_argument("--retries", type=int, default=1, help="Hata olursa tekrar deneme sayısı")
    ap.add_argument("--timeout", type=int, default=300, help="Her task için timeout (saniye)")
    ap.add_argument("--backoff", type=float, default=5.0, help="Retry arası artan bekleme (saniye)")
    ap.add_argument("--gap", type=float, default=2.0, help="Task'lar arasında bekleme (saniye)")
    ap.add_argument("--only", type=str, default="", help="Sadece şu task'lar (virgül): örn investing_news,tradingview")
    ap.add_argument("--skip", type=str, default="", help="Şu task'ları atla (virgül)")
    ap.add_argument("--with-score", action="store_true", help="Bittiğinde runner/score_all.py varsa çalıştır")
    args = ap.parse_args()

    all_tasks = _detect_available_tasks()
    wanted = list(all_tasks.keys())

    if args.only:
        only = [x.strip() for x in args.only.split(",") if x.strip()]
        wanted = [x for x in wanted if x in only]
        if not wanted:
            log("Uyarı: --only sonucu boş; hiçbir task yok.")
            return

    if args.skip:
        skip = set([x.strip() for x in args.skip.split(",") if x.strip()])
        wanted = [x for x in wanted if x not in skip]

    log(f"Başlıyor (SERİ) → Tasks: {', '.join(wanted)} | retries={args.retries}, timeout={args.timeout}s, gap={args.gap}s")

    t0 = time.time()
    results = []

    # --- SERİ KOŞU ---
    for name in wanted:
        meta = all_tasks[name]
        cmd = meta["cmd"]
        # Her task öncesi minik bir jitter ile UC race riskini iyice düşür
        time.sleep(0.4)
        res = run_with_retry(name, cmd, args.retries, args.timeout, args.backoff)
        results.append(res)
        # Task sonrası küçük ara
        time.sleep(max(0.0, args.gap))

    ok = [r for r in results if r[1]]
    ko = [r for r in results if not r[1]]
    log("-" * 60)
    log(f"ÖZET: {len(ok)} OK, {len(ko)} FAIL | {time.time()-t0:.1f}s")

    # Health check
    for name in wanted:
        _post_health(name, all_tasks[name]["outfile"])

    # Skorlama
    if args.with_score:
        score_py = ROOT / "runner/score_all.py"
        if score_py.exists():
            log("Skorlama başlatılıyor…")
            rc = run_cmd("python3 -m runner.score_all", timeout=300)
            if rc == 0:
                log("Skorlama bitti ✓")
            else:
                log(f"Skorlama hata (rc={rc})")
        else:
            log("Skorlama atlandı (runner/score_all.py yok).")

if __name__ == "__main__":
    main()
