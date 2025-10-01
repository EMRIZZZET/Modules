#utils/helpers.py
import os
import sys
import json
import math
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime,timezone
from pathlib import Path
from typing import Optional,Iterable,Dict,Any,List

def utcnow_iso() -> str:
    """UTC now as ISO string."""
    return datetime.now(tz=timezone.utc).isoformat()

def setup_logger(log_path: Path) -> logging.Logger:
    """
    Uygulama logger'ı (dosyaya dönen + stdout'a yazan).
    Tekrarlı çağrıda handler eklemez.
    """
    logger = logging.getLogger("btcparser")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)

    # Dosya logu - rotate
    log_path.parent.mkdir(parents=True, exist_ok=True)
    fh = RotatingFileHandler(
        log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
    )
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    # Konsol logu
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    return logger

def append_jsonl(path: Path, obj: Dict[str,Any]) -> None:
    """json objesini tek satır halinde .jsonl dosyasına ekler
    -ensure_ascii=False -> türkçe/emoji bozulmaz
    -her satırda bir json -> jsonl formatı
    """
    path.parent.mkdir(parents=True,exist_ok=True) #klasör yoksa olustur
    with open(path,"a",encoding="utf-8") as f:
        f.write(json.dumps(obj,ensure_ascii=False) + "\n") #satır ekle
    
    
def read_text_lines(path:Path) -> List[str]:
    """metin dosyasını satır listesi olarak okur; yoksa boş liste döner"""
    if not path.exists():
        return []
    with open(path,"r",encoding="utf-8") as f:
        return [ln.rstrip("\n") for ln in f]
    

def split_blocks(lines : Iterable[str]) -> Iterable[str]:
    """ boş satırlarla ayrılmıs bloklar yield eder.
    çok satırlı mesaj parse ı için faydalı
    """
    block: List[str] = []
    for ln in lines:
        if not ln.strip():
            if block:
                yield "\n".join(block)
                block = []
        else:
            block.append(ln)
    if block:
        yield "\n".join(block)


def safe_float(s:str) -> Optional[float]:
    """sayısal stringi güvenli sekilde floata çevir (virgül boşluk temizler)"""
    try:
        return float(s.replace(",","").strip())
    except Exception :
        return None