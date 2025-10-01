import json, sys, time

def log(level, msg, **kwargs):
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "level": level.upper(),
        "msg": msg,
        **kwargs
    }
    sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")
    sys.stdout.flush()

info = lambda m, **k: log("info", m, **k)
warn = lambda m, **k: log("warn", m, **k)
err  = lambda m, **k: log("error", m, **k)
