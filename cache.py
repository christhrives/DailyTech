import sqlite3
import hashlib
import time
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "cache.db")

def _db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_cache (
        key TEXT PRIMARY KEY,
        title_zh TEXT, explain TEXT, implications TEXT, category TEXT,
        created_at REAL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS read_log (
        url TEXT PRIMARY KEY, read_at REAL
    )""")
    conn.commit()
    return conn

def cache_key(title: str, url: str) -> str:
    return hashlib.md5(f"{title}{url}".encode()).hexdigest()

def get_ai_cache(title: str, url: str):
    try:
        conn = _db()
        row = conn.execute(
            "SELECT title_zh, explain, implications, category FROM ai_cache WHERE key=?",
            (cache_key(title, url),)
        ).fetchone()
        conn.close()
        return row
    except Exception:
        return None

def set_ai_cache(title, url, title_zh, explain, implications, category):
    try:
        conn = _db()
        conn.execute(
            "INSERT OR REPLACE INTO ai_cache VALUES (?,?,?,?,?,?)",
            (cache_key(title, url), title_zh, explain, implications, category, time.time())
        )
        conn.commit()
        conn.close()
    except Exception:
        pass

def mark_read(url: str):
    if not url: return
    try:
        conn = _db()
        conn.execute("INSERT OR REPLACE INTO read_log VALUES (?,?)", (url, time.time()))
        conn.commit()
        conn.close()
    except Exception:
        pass

def get_read_urls() -> set:
    try:
        conn = _db()
        rows = conn.execute("SELECT url FROM read_log").fetchall()
        conn.close()
        return {r[0] for r in rows}
    except Exception:
        return set()
