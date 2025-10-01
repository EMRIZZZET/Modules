"""
Basit dosya kilidi (overlap engelleme):
- cron + manuel tetik aynı anda gelse bile yalnızca bir süreç çalışır.
- "bayat" kilitleri (ör. süreç çöktü ve kilit kaldı) belirli süreden sonra temizler.
"""
import os, time
from contextlib import contextmanager
from .logger import info, warn

@contextmanager
def file_lock(lock_path, stale_sec=3600):
    # Bayat kilit dosyasını temizle (1 saatten eskiyse)
    if os.path.exists(lock_path):
        age = time.time() - os.path.getmtime(lock_path)
        if age > stale_sec:
            warn("stale lock detected, removing", lock=str(lock_path), age=int(age))
            try:
                os.remove(lock_path)
            except OSError:
                pass
    try:
        # Kilidi oluştur
        with open(lock_path, "w") as f:
            f.write(str(os.getpid()))
        info("lock acquired", lock=str(lock_path))
        yield
    finally:
        # Kilidi bırak
        try:
            if os.path.exists(lock_path):
                os.remove(lock_path)
                info("lock released", lock=str(lock_path))
        except OSError:
            pass
