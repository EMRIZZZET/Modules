#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
final_skor.py
Modüler, bakımı kolay ve hata yönetimi güçlü bir skor hesaplama pipeline’ı.
"""

import os
import sys
import json
import subprocess
import time
import datetime
from typing import Optional, Dict, Any, Tuple, List
from pathlib import Path
from dotenv import load_dotenv

# ------------------ #
#   Global Ayarlar   #
# ------------------ #

load_dotenv()

PY = sys.executable
ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"

DENEME = ROOT / "deneme1.py"
ANALYZE = ROOT / "analyze_mobile.py"
SKOR = ROOT / "skor.py"


# ------------------ #
#  Yardımcı Fonksiyonlar
# ------------------ #

def jprint(obj: Dict[str, Any]) -> None:
    """JSON objesini tek satır, UTF-8 ve düzenli şekilde yazdır."""
    print(json.dumps(obj, ensure_ascii=False, separators=(",", ": ")), flush=True)


def fail(step: str, **kwargs) -> None:
    """Hata mesajını JSON olarak bas ve çık."""
    payload = {"ok": False, "step": step}
    payload.update(kwargs)
    jprint(payload)
    sys.exit(1)


def run_step(cmd: List[str], timeout: int = 3600) -> Tuple[int, str, str]:
    """
    Komutu çalıştır; stdout'u canlı olarak terminale akıt (tee), aynı zamanda topla.
    stderr'i stdout'a birleştiriyoruz (STDOUT), JSON parse için tek kanaldan okuyoruz.
    """
    # Çocuk süreçlerin anlık yazması için:
    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"

    # İnsan gözü için komutu göster
    print(f"\n▶ Çalıştırılıyor: {' '.join(cmd)}", flush=True)

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,          # satır bazlı
            env=env
        )
    except Exception as e:
        fail("run_step_spawn", error=str(e))

    collected: List[str] = []
    start = time.time()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip("\n")
            # Ekrana anlık bas
            print(f"  {line}", flush=True)
            collected.append(line + "\n")
        rc = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        fail("run_step", error=f"Komut zaman aşımına uğradı: {' '.join(cmd)}")
    except Exception as e:
        proc.kill()
        fail("run_step", error=f"Çalıştırma hatası: {e}")

    out_text = "".join(collected)
    # stderr'i STDOUT'a merge ettiğimiz için boş döndürüyoruz
    return rc, out_text, ""

def last_json_from_stdout(stdout: str) -> Optional[Dict[str, Any]]:
    """
    stdout içinde geçen son GEÇERLİ JSON objesini yakalar.
    Tek satırlık JSON'ları da, çok satırlı blokları da destekler.
    """
    lines = stdout.splitlines()
    last_obj = None

    # 1) Önce tek satırlıkları dene (hızlı yol)
    for line in lines:
        s = line.strip()
        if not s:
            continue
        if s.startswith("{") or s.startswith("["):
            try:
                last_obj = json.loads(s)
            except json.JSONDecodeError:
                pass  # tek satırlık değilmiş

    # 2) Çok satırlı blok avcısı (brace-accumulation)
    buf: List[str] = []
    depth = 0
    in_block = False

    for line in lines:
        for ch in line:
            if ch == '{':
                depth += 1
                in_block = True
            elif ch == '}':
                depth -= 1
        if in_block:
            buf.append(line)
            if in_block and depth == 0:
                blob = "\n".join(buf).strip()
                try:
                    obj = json.loads(blob)
                    last_obj = obj
                except json.JSONDecodeError:
                    pass
                buf = []
                in_block = False

    return last_obj


def ensure_dirs() -> None:
    """Gerekli klasörleri oluştur."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROC_DIR.mkdir(parents=True, exist_ok=True)


def find_recent_summary_file(within_seconds: int = 120) -> Optional[Path]:
    """Son X saniye içinde oluşturulmuş summary dosyasını bul."""
    now = time.time()
    candidates = [
        (p.stat().st_mtime, p)
        for p in PROC_DIR.glob("score_summary_*.json")
        if now - p.stat().st_mtime < within_seconds
    ]
    return max(candidates, default=(None, None))[1]


# ------------------ #
#       Main Flow
# ------------------ #

def main() -> None:
    ensure_dirs()

    # 0) Ön kontrol: API anahtarı
    if not os.getenv("OPENAI_API_KEY"):
        fail("precheck", error="OPENAI_API_KEY çevre değişkeni yok (.env içine ekleyin).")

    summary: Dict[str, Any] = {
        "ok": True,
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "steps": []
    }

    # 1) SCRAPE
    print("\n=== [1/3] SCRAPE (deneme1.py) ===", flush=True)
    if not DENEME.exists():
        fail("scrape", error=f"Bulunamadı: {DENEME}")

    rc, out, err = run_step([PY, "-u", str(DENEME)])
    scrape_result = last_json_from_stdout(out)
    summary["steps"].append({"name": "scrape", "rc": rc, "stderr": err, "result": scrape_result})

    if rc != 0 or not scrape_result or not scrape_result.get("ok"):
        fail("scrape", stdout=out, stderr=err)

    raw_file = scrape_result.get("path")

    # 2) ANALYZE
    print("\n=== [2/3] ANALYZE (analyze_mobile.py) ===", flush=True)
    if not ANALYZE.exists():
        fail("analyze", error=f"Bulunamadı: {ANALYZE}")

    rc, out, err = run_step([PY, "-u", str(ANALYZE), raw_file])
    analyze_result = last_json_from_stdout(out)
    summary["steps"].append({"name": "analyze", "rc": rc, "stderr": err, "result": analyze_result})

    if rc != 0 or not analyze_result or not analyze_result.get("ok"):
        fail("analyze", stdout=out, stderr=err)

    processed_file = analyze_result.get("out")

    # 3) SCORE
    print("\n=== [3/3] SCORE (skor.py) ===", flush=True)
    if not SKOR.exists():
        fail("score", error=f"Bulunamadı: {SKOR}")

    rc, out, err = run_step([PY, "-u", str(SKOR), "--file", processed_file])
    score_result = last_json_from_stdout(out)
    summary["steps"].append({"name": "score", "rc": rc, "stderr": err, "result": score_result})

    if rc != 0 or not score_result or not score_result.get("ok"):
        fail("score", stdout=out, stderr=err)

    # 4) Final Özet
    recent_summary = find_recent_summary_file()
    final_summary = {
        "ok": True,
        "scraped_file": raw_file,
        "processed_file": processed_file,
        "final_score": score_result.get("score"),
        "stance": score_result.get("stance"),
        "uncertainty_se": score_result.get("uncertainty_se"),
        "used_observations": score_result.get("used"),
        "observations_total": score_result.get("observations"),
        "influencer_breakdown": score_result.get("influencer_breakdown"),
        # Path -> str (önceki JSON serialization hatasını düzelt)
        "saved_summary_json": str(recent_summary) if recent_summary else None,
    }

    summary["final"] = final_summary
    print("\n=== [FINAL] Özet ===", flush=True)
    jprint(summary)


if __name__ == "__main__":
    main()
