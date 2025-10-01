# runner/main.py
# -*- coding: utf-8 -*-
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")  # OPENAI_API_KEY vs.

PY = sys.executable
ANALYZED = ROOT / "data/processed/analyzed.jsonl"
SCORE_OUT = ROOT / "data/processed/news_score_latest.json"

def run(name: str, cmd: list[str], cwd: Path = ROOT):
    print(f"\n[{name}] $ {' '.join(cmd)}")
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(cwd))
    dt = time.time() - t0
    if proc.returncode != 0:
        raise SystemExit(f"[{name}] FAILED (exit {proc.returncode})")
    print(f"[{name}] OK in {dt:.1f}s")

def ensure_openai():
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY missing. Set it in .env or export in shell.")

def main():
    ap = argparse.ArgumentParser(description="Crypto Sentiment Engine main runner")
    ap.add_argument("--skip-scrape", action="store_true", help="Scraper adımını atla")
    ap.add_argument("--skip-analyze", action="store_true", help="OpenAI analiz adımını atla")
    ap.add_argument("--limit", type=int, default=0, help="Analyzer için ilk N (0=hepsi)")
    ap.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4o-2024-08-06"))
    ap.add_argument("--archive", action="store_true", help="Skoru tarihli arşivle")
    args = ap.parse_args()

    # 1) Scrapers
    if not args.skip_scrape:
        run("scrape", [PY, "-m", "runner.job_runner"])
    else:
        print("[scrape] skipped")

    # 2) OpenAI analiz
    if not args.skip_analyze:
        ensure_openai()
        ANALYZED.parent.mkdir(parents=True, exist_ok=True)
        run("analyze", [
            PY, "-m", "analyzer.gpt_analyzer",
            "--in-dir", "data/raw",
            "--out", str(ANALYZED.relative_to(ROOT)),
            "--limit", str(args.limit),
            "--model", args.model,
        ])
    else:
        print("[analyze] skipped")

    if not ANALYZED.exists():
        raise SystemExit(f"Analyzer çıktısı yok: {ANALYZED}")

    # 3) Skor
    SCORE_OUT.parent.mkdir(parents=True, exist_ok=True)
    run("score", [
        PY, "-m", "analyzer.score_news",
        "--in", str(ANALYZED.relative_to(ROOT)),
        "--out", str(SCORE_OUT.relative_to(ROOT)),
    ])

    with SCORE_OUT.open("r", encoding="utf-8") as f:
        res = json.load(f)

    print("\n================ FINAL ================")
    print(f"News Score: {res.get('news_score')}")
    print(f"Items     : {res.get('meta',{}).get('n_items')}")
    print(f"By Source : {res.get('by_source')}")
    print("=======================================\n")

    if args.archive:
        hist = ROOT / "data/processed/history"
        hist.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dst = hist / f"news_score_{ts}.json"
        shutil.copy2(SCORE_OUT, dst)
        print(f"[archive] saved -> {dst}")

if __name__ == "__main__":
    main()
