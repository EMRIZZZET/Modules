"""
Konsol + cron/systemd için sade JSON loglayıcı.
- INFO/WARN/ERROR seviyeleri
- İstanbul saatinde timestamp
"""
import json, sys
from datetime import datetime
from dateutil import tz

IST = tz.gettz("Europe/Istanbul")

def _emit(level: str, msg: str, **kwargs):
    payload = {
        "ts": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
        "level": level.upper(),
        "msg": msg
    }
    if kwargs:
        payload.update(kwargs)
    # ERROR'ları stderr'e, geri kalanını stdout'a yaz
    stream = sys.stdout if level.lower() != "error" else sys.stderr
    print(json.dumps(payload, ensure_ascii=False), file=stream)

def info(msg: str, **kw):  _emit("info", msg, **kw)
def warn(msg: str, **kw):  _emit("warn", msg, **kw)
def error(msg: str, **kw): _emit("error", msg, **kw)
