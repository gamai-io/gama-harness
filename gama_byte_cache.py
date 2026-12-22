import hashlib
import os
import re
import sqlite3
import threading
import time
import unicodedata

_WS = re.compile(r"\s+")
_EOT = b"\xff\xff"
_PUNCT = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                        "\u2013": "-", "\u2014": "-", "\u00a0": " "})
# _LOCK cuva samo in-memory statistiku (_STATS); nikad se ne drzi preko SQLite I/O.
_LOCK = threading.RLock()
_STATS = {"lookups": 0, "hits": 0, "model_reject": 0}
_STATS_CACHE = {"ts": 0.0, "entries": 0, "live": 0}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS byte_alias (
    byte_hash TEXT PRIMARY KEY,
    orig_hash TEXT NOT NULL,
    created   REAL NOT NULL,
    expires   REAL NOT NULL
)
"""
# BYTE_CACHE_NONBLOCK_V2: shema se inicijalizuje jednom po putanji (zaseban
# kratki init lock + flag), a svaka operacija koristi kratkotrajnu vezu sa
# malim timeoutom i fail-open je ako je baza zakljucana/spora.
_INIT_LOCK = threading.Lock()
_SCHEMA_READY = set()
_DB_TIMEOUT_S = 0.2
_DB_BUSY_TIMEOUT_MS = int(_DB_TIMEOUT_S * 1000)


def _db_path():
    return os.environ.get("GAMA_EXACT_CACHE_DB", "/opt/gama-harness/_exact_cache.db")


def _new_conn(path):
    """Kratka SQLite veza sa malim timeoutom; baca izuzetak (pozivalac fail-open)."""
    conn = sqlite3.connect(path, timeout=_DB_TIMEOUT_S)
    try:
        conn.execute("PRAGMA busy_timeout=%d" % _DB_BUSY_TIMEOUT_MS)
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        raise
    return conn


def _close_quiet(conn):
    try:
        if conn is not None:
            conn.close()
    except Exception:
        pass


def _ensure_schema(path):
    """Inicijalizuj WAL + tabelu + migraciju jednom po putanji (bez _LOCK)."""
    if path in _SCHEMA_READY:
        return
    with _INIT_LOCK:
        if path in _SCHEMA_READY:
            return
        parent = os.path.dirname(path)
        if parent:
            try:
                os.makedirs(parent, exist_ok=True)
            except Exception:
                pass
        conn = _new_conn(path)
        try:
            try:
                conn.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            conn.execute(_SCHEMA)
            try:
                conn.execute("ALTER TABLE byte_alias ADD COLUMN origin_model TEXT DEFAULT ''")
            except Exception:
                pass
            conn.commit()
        finally:
            _close_quiet(conn)
        _SCHEMA_READY.add(path)


def _connect():
    """Vrati kratkotrajnu vezu (za backwards-compat pozive); baca izuzetak."""
    path = _db_path()
    _ensure_schema(path)
    return _new_conn(path)


def eot_stream(messages):
    parts = []
    for m in messages or []:
        if isinstance(m, str):
            parts.append(m)
        elif isinstance(m, dict):
            c = m.get("content")
            if isinstance(c, str):
                parts.append(c)
            elif isinstance(c, list):
                for x in c:
                    if isinstance(x, dict) and isinstance(x.get("text"), str):
                        parts.append(x["text"])
    text = unicodedata.normalize("NFC", "\n".join(parts))
    text = text.translate(_PUNCT)
    text = _WS.sub(" ", text).strip().lower()
    out = []
    for tok in text.split(" "):
        if tok:
            out.append(tok.encode("utf-8"))
            out.append(_EOT)
    return b"".join(out)


def byte_key(messages, model="", tool_sig=""):
    try:
        stream = eot_stream(messages)
        blob = str(tool_sig).encode("utf-8") + b"|" + stream
        return "b2:" + hashlib.sha256(blob).hexdigest()
    except Exception:
        return ""


def alias_put(orig_hash, byte_hash, ttl=900, origin_model=""):
    try:
        if not orig_hash or not byte_hash:
            return False
        now = time.time()
        try:
            ttl_s = float(ttl)
        except Exception:
            ttl_s = 900.0
        conn = _connect()
        try:
            conn.execute(
                "INSERT OR REPLACE INTO byte_alias(byte_hash, orig_hash, created, expires, origin_model) VALUES (?,?,?,?,?)",
                (str(byte_hash), str(orig_hash), now, now + ttl_s, str(origin_model or "")),
            )
            conn.commit()
            return True
        finally:
            _close_quiet(conn)
    except Exception:
        return False


def _family(model):
    return str(model or "").split("/")[-1].split("-")[0].lower()


def alias_get(byte_hash, model=""):
    conn = None
    try:
        if not byte_hash:
            return None
        with _LOCK:
            _STATS["lookups"] += 1
        conn = _connect()
        row = conn.execute(
            "SELECT orig_hash, expires, origin_model FROM byte_alias WHERE byte_hash=?", (str(byte_hash),)
        ).fetchone()
        _close_quiet(conn)
        conn = None
        if row is None or float(row[1]) <= time.time():
            return None
        want = _family(model)
        have = _family(row[2])
        if want and have and want != have:
            with _LOCK:
                _STATS["model_reject"] += 1
            return None
        import gama_token_budget as _TB
        out = _TB.get_cached(row[0])
        if out is not None:
            with _LOCK:
                _STATS["hits"] += 1
        return out
    except Exception:
        return None
    finally:
        _close_quiet(conn)


def stats():
    """BYTE_CACHE_NONBLOCK_V1: /health ne smije drzati _LOCK preko SQLite I/O.
    Citaj kratkotrajnom zasebnom konekcijom (busy_timeout 100ms) van locka, uz 5s kes."""
    try:
        now = time.time()
        if (now - float(_STATS_CACHE.get("ts") or 0.0)) < 5.0:
            return {"entries": int(_STATS_CACHE.get("entries") or 0),
                    "live": int(_STATS_CACHE.get("live") or 0),
                    "path": _db_path(), "runtime": dict(_STATS)}
        path = _db_path()
        total = live = None
        if os.path.exists(path):
            conn = None
            try:
                conn = sqlite3.connect(path, timeout=0.1)
                conn.execute("PRAGMA busy_timeout=100")
                total = conn.execute("SELECT COUNT(*) FROM byte_alias").fetchone()[0]
                live = conn.execute("SELECT COUNT(*) FROM byte_alias WHERE expires>?", (now,)).fetchone()[0]
            except Exception:
                total = live = None
            finally:
                try:
                    if conn is not None:
                        conn.close()
                except Exception:
                    pass
        if total is not None:
            _STATS_CACHE["entries"] = int(total or 0)
            _STATS_CACHE["live"] = int(live or 0)
        _STATS_CACHE["ts"] = now
        return {"entries": int(_STATS_CACHE.get("entries") or 0),
                "live": int(_STATS_CACHE.get("live") or 0),
                "path": path, "runtime": dict(_STATS)}
    except Exception:
        return {"entries": int(_STATS_CACHE.get("entries") or 0),
                "live": int(_STATS_CACHE.get("live") or 0),
                "path": _db_path(), "runtime": dict(_STATS)}
