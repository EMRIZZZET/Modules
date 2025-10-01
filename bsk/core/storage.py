import os, json, sqlite3
from config.settings import SQLITE_PATH, JSONL_PATH
from utils.log import info

DDL = """
CREATE TABLE IF NOT EXISTS dedup (
  key TEXT PRIMARY KEY,
  created_at TEXT DEFAULT (datetime('now'))
);
"""

def _db():
    os.makedirs(os.path.dirname(SQLITE_PATH), exist_ok=True)
    conn = sqlite3.connect(SQLITE_PATH)
    conn.execute(DDL)
    return conn

def seen(key: str) -> bool:
    conn = _db()
    try:
        cur = conn.execute("SELECT 1 FROM dedup WHERE key = ?", (key,))
        return cur.fetchone() is not None
    finally:
        conn.close()

def mark(key: str):
    conn = _db()
    try:
        conn.execute("INSERT OR IGNORE INTO dedup(key) VALUES(?)", (key,))
        conn.commit()
    finally:
        conn.close()

def append_jsonl(item: dict):
    os.makedirs(os.path.dirname(JSONL_PATH), exist_ok=True)
    with open(JSONL_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")
    info("saved", path=JSONL_PATH)
