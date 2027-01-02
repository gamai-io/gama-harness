# -*- coding: utf-8 -*-
"""Opt-in per-session JSON file store (SESSION_DIR_STORE_V1).

Enabled only when ``GAMA_SESSION_STORE`` is one of: dir, directory, files, 1, on, true.
Otherwise callers keep the monolith ``_sessions.json`` default.

Layout::

    <store_dir>/<sha256(sid)[:32]>.json       # 0600, atomic write
    <store_dir>/<sha256(sid)[:32]>.json.lock  # cross-process flock

``store_dir`` = ``GAMA_SESSION_STORE_DIR`` if set, else
``DATA_DIR/sessions`` where DATA_DIR = abspath(expanduser(GAMA_DATA_DIR)) if set
else the repo WORKDIR (directory of this module).
"""
try:
    import fcntl
except Exception:  # pragma: no cover - non-POSIX fallback
    fcntl = None
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time

ENABLE_VALUES = frozenset(("dir", "directory", "files", "1", "on", "true"))
SQLITE_VALUES = frozenset(("sqlite", "sqlite3", "wal", "db"))
DEFAULT_HIST_MAX = 1000
STORE_VERSION = 1

_THREAD_LOCKS = {}
_THREAD_LOCKS_GUARD = threading.Lock()
_SQLITE_INIT_LOCK = threading.RLock()


def _repo_workdir():
    return os.path.dirname(os.path.abspath(__file__))


def _data_root():
    env = str(os.environ.get("GAMA_DATA_DIR") or "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    st = str(os.environ.get("GAMA_STATE_DIR") or "").strip()
    if st:
        return os.path.abspath(os.path.expanduser(st))
    return _repo_workdir()


def _hist_max():
    try:
        raw = str(os.environ.get("GAMA_SESSION_HIST_MAX") or "").strip()
        if raw:
            v = int(raw)
            if v > 0:
                return v
    except Exception:
        pass
    return DEFAULT_HIST_MAX


def dir_enabled():
    raw = str(os.environ.get("GAMA_SESSION_STORE") or "").strip().lower()
    return raw in ENABLE_VALUES


def sqlite_enabled():
    raw = str(os.environ.get("GAMA_SESSION_STORE") or "").strip().lower()
    return raw in SQLITE_VALUES


def store_enabled():
    return dir_enabled() or sqlite_enabled()


def store_dir(base=None):
    if base is not None and str(base).strip() != "":
        return os.path.abspath(os.path.expanduser(str(base)))
    env = str(os.environ.get("GAMA_SESSION_STORE_DIR") or "").strip()
    if env:
        return os.path.abspath(os.path.expanduser(env))
    return os.path.join(_data_root(), "sessions")


def _is_db_file(p):
    return str(p).lower().endswith(".db")


def sqlite_path(base=None):
    env = str(os.environ.get("GAMA_SESSION_DB") or "").strip()
    if env:
        path = os.path.abspath(os.path.expanduser(env))
    elif base is not None and str(base).strip() != "":
        b = os.path.abspath(os.path.expanduser(str(base)))
        path = b if _is_db_file(b) else os.path.join(b, "sessions.db")
    else:
        sdir = str(os.environ.get("GAMA_SESSION_STORE_DIR") or "").strip()
        if sdir:
            d = os.path.abspath(os.path.expanduser(sdir))
            path = d if _is_db_file(d) else os.path.join(d, "sessions.db")
        else:
            path = os.path.join(_data_root(), "sessions.db")
    if os.path.islink(path):
        raise ValueError("sqlite db is a symlink")
    parent = os.path.dirname(path) or "."
    if os.path.islink(parent):
        raise ValueError("sqlite db dir is a symlink")
    return path


def _sid_hash(sid):
    if isinstance(sid, bytes):
        b = sid
    else:
        b = str(sid).encode("utf-8")
    return hashlib.sha256(b).hexdigest()[:32]


def _validate_sid(sid):
    if sid is None or isinstance(sid, bool):
        raise ValueError("invalid sid")
    if isinstance(sid, bytes):
        if not sid:
            raise ValueError("invalid sid")
        return sid.decode("utf-8", "replace")
    s = str(sid)
    if not s:
        raise ValueError("invalid sid")
    return s


def session_path(sid, base=None):
    s = _validate_sid(sid)
    d = store_dir(base)
    if os.path.islink(d):
        raise ValueError("store dir is a symlink")
    return os.path.join(d, _sid_hash(s) + ".json")


def _thread_lock(key):
    with _THREAD_LOCKS_GUARD:
        lk = _THREAD_LOCKS.get(key)
        if lk is None:
            lk = threading.RLock()
            _THREAD_LOCKS[key] = lk
        return lk


class _SessionLock(object):
    """Per-session cross-process lock: thread RLock + fcntl.flock on <file>.lock."""

    def __init__(self, path):
        self.path = path
        self.lock_path = path + ".lock"
        self._tl = _thread_lock(self.lock_path)
        self._fd = None

    def __enter__(self):
        self._tl.acquire()
        try:
            if os.path.islink(self.lock_path):
                raise ValueError("lock file is a symlink")
            if fcntl is None:
                return self
            flags = os.O_CREAT | os.O_RDWR
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            fd = os.open(self.lock_path, flags, 0o600)
            try:
                os.fchmod(fd, 0o600)
            except Exception:
                pass
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
            except OSError:
                os.close(fd)
                raise
            self._fd = fd
            return self
        except Exception:
            self._tl.release()
            raise

    def __exit__(self, exc_type, exc, tb):
        fd = self._fd
        self._fd = None
        if fd is not None:
            try:
                try:
                    if fcntl is not None:
                        fcntl.flock(fd, fcntl.LOCK_UN)
                except Exception:
                    pass
                os.close(fd)
            except Exception:
                pass
        try:
            self._tl.release()
        except Exception:
            pass
        return False


def _ensure_dir(d):
    if os.path.islink(d):
        raise ValueError("store dir is a symlink")
    os.makedirs(d, mode=0o700, exist_ok=True)
    if os.path.islink(d):
        raise ValueError("store dir is a symlink")
    try:
        os.chmod(d, 0o700)
    except Exception:
        pass


def _read_json_file(path):
    """Read regular non-symlink JSON file; return parsed object or raise."""
    if os.path.islink(path):
        raise ValueError("symlink rejected")
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags)
    try:
        st = os.fstat(fd)
        if not os.path.isfile(path) and st.st_mode & 0o170000 != 0o100000:
            raise ValueError("not a regular file")
        chunks = []
        while True:
            b = os.read(fd, 65536)
            if not b:
                break
            chunks.append(b)
        raw = b"".join(chunks)
    finally:
        os.close(fd)
    return json.loads(raw.decode("utf-8", "replace"))


def _quarantine(path):
    try:
        if os.path.islink(path):
            return None
        dst = path + ".corrupt.%d" % int(time.time())
        os.replace(path, dst)
        try:
            os.chmod(dst, 0o600)
        except Exception:
            pass
        return dst
    except Exception:
        return None


def _chmod_sqlite(path):
    for p in (path, path + "-wal", path + "-shm"):
        try:
            if os.path.exists(p) and not os.path.islink(p):
                os.chmod(p, 0o600)
        except Exception:
            pass


def _quarantine_sqlite(path):
    moved = []
    ts = int(time.time())
    dst = path + ".corrupt.%d" % ts
    n = 1
    while os.path.lexists(dst):
        dst = path + ".corrupt.%d.%d" % (ts, n)
        n += 1
    for suf, target in (("", dst), ("-wal", dst + "-wal"), ("-shm", dst + "-shm")):
        src = path + suf
        try:
            if os.path.islink(src) or not os.path.exists(src):
                continue
            os.replace(src, target)
            try:
                os.chmod(target, 0o600)
            except Exception:
                pass
            moved.append(target)
        except Exception:
            continue
    return dst if moved else None


def _sqlite_init_conn(path):
    conn = sqlite3.connect(path, timeout=30)
    conn.isolation_level = None
    try:
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.OperationalError:
            pass
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            "sid TEXT PRIMARY KEY, messages TEXT NOT NULL, ts REAL NOT NULL, v INTEGER NOT NULL)"
        )
        conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        return conn
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        raise


def _sqlite_conn(base=None):
    path = sqlite_path(base)
    d = os.path.dirname(path) or "."
    _ensure_dir(d)
    if os.path.islink(path):
        raise ValueError("sqlite db is a symlink")
    with _SQLITE_INIT_LOCK:
        last_ex = None
        for attempt in range(8):
            try:
                conn = _sqlite_init_conn(path)
                _chmod_sqlite(path)
                return conn
            except sqlite3.OperationalError as ex:
                last_ex = ex
                msg = str(ex).lower()
                if "locked" in msg or "busy" in msg or "no such table" in msg:
                    time.sleep(0.02 * (attempt + 1))
                    continue
                raise
            except sqlite3.DatabaseError as ex:
                last_ex = ex
                if attempt == 0:
                    try:
                        _quarantine_sqlite(path)
                    except Exception:
                        pass
                    continue
                raise
        if last_ex is not None:
            raise last_ex
        raise sqlite3.DatabaseError("sqlite open failed")


def _parse_row_msgs(raw, sid=None):
    try:
        msgs = json.loads(raw)
    except Exception:
        return None
    if not isinstance(msgs, list):
        return None
    return msgs


def load_session(sid, base=None):
    if sqlite_enabled():
        try:
            s = _validate_sid(sid)
            path = sqlite_path(base)
        except Exception:
            return None
        if not os.path.lexists(path) or os.path.islink(path):
            return None
        conn = None
        try:
            conn = _sqlite_conn(base)
            row = conn.execute(
                "SELECT messages, v FROM sessions WHERE sid = ?", (s,)
            ).fetchone()
        except Exception:
            return None
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        if not row:
            return None
        if row[1] != STORE_VERSION:
            return None
        msgs = _parse_row_msgs(row[0], s)
        if msgs is None:
            return None
        return msgs
    try:
        path = session_path(sid, base)
    except Exception:
        return None
    if not os.path.lexists(path):
        return None
    if os.path.islink(path):
        return None
    try:
        obj = _read_json_file(path)
    except Exception:
        _quarantine(path)
        return None
    if not isinstance(obj, dict):
        _quarantine(path)
        return None
    if obj.get("v") != STORE_VERSION:
        return None
    msgs = obj.get("messages")
    if not isinstance(msgs, list):
        _quarantine(path)
        return None
    if "sid" in obj and str(obj.get("sid")) != _validate_sid(sid):
        return None
    return msgs


def load_all(base=None):
    out = {}
    if sqlite_enabled():
        try:
            path = sqlite_path(base)
        except Exception:
            return out
        if not os.path.lexists(path) or os.path.islink(path):
            return out
        conn = None
        try:
            conn = _sqlite_conn(base)
            rows = conn.execute("SELECT sid, messages, v FROM sessions").fetchall()
        except Exception:
            return out
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        for sid, raw, v in rows:
            if v != STORE_VERSION or not isinstance(sid, str) or not sid:
                continue
            msgs = _parse_row_msgs(raw, sid)
            if msgs is None:
                continue
            out[sid] = msgs
        return out
    try:
        d = store_dir(base)
    except Exception:
        return out
    if not os.path.isdir(d) or os.path.islink(d):
        return out
    try:
        names = os.listdir(d)
    except Exception:
        return out
    for name in names:
        if not name.endswith(".json") or len(name) != 32 + 5:
            continue
        stem = name[:-5]
        if any(c not in "0123456789abcdef" for c in stem):
            continue
        p = os.path.join(d, name)
        if os.path.islink(p) or not os.path.isfile(p):
            continue
        try:
            obj = _read_json_file(p)
        except Exception:
            _quarantine(p)
            continue
        if not isinstance(obj, dict) or obj.get("v") != STORE_VERSION:
            continue
        sid = obj.get("sid")
        msgs = obj.get("messages")
        if not isinstance(sid, str) or not sid or not isinstance(msgs, list):
            continue
        if _sid_hash(sid) != stem:
            continue
        out[sid] = msgs
    return out


def _write_atomic(path, payload):
    d = os.path.dirname(path)
    _ensure_dir(d)
    if os.path.islink(path):
        raise ValueError("target is a symlink")
    data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".tmp.", suffix=".json", dir=d)
    try:
        try:
            os.fchmod(fd, 0o600)
        except Exception:
            pass
        with os.fdopen(fd, "wb") as fh:
            fd = None
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if os.path.islink(tmp):
            raise ValueError("tmp is a symlink")
        os.chmod(tmp, 0o600)
        if os.path.islink(path):
            raise ValueError("target is a symlink")
        os.replace(tmp, path)
        tmp = None
        try:
            dfd = os.open(d, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except Exception:
            pass
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass
        if tmp is not None:
            try:
                os.unlink(tmp)
            except Exception:
                pass
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
    return path


def _save_file_unlocked(s, msgs, path):
    if os.path.islink(path):
        raise ValueError("target is a symlink")
    payload = {
        "v": STORE_VERSION,
        "sid": s,
        "messages": msgs,
        "ts": time.time(),
    }
    return _write_atomic(path, payload)


def save_session(sid, messages, base=None, hist_max=None):
    s = _validate_sid(sid)
    if not isinstance(messages, (list, tuple)):
        raise ValueError("messages must be a list")
    cap = _hist_max() if hist_max is None else int(hist_max)
    msgs = list(messages)
    if cap and cap > 0 and len(msgs) > cap:
        msgs = msgs[-cap:]
    if sqlite_enabled():
        path = sqlite_path(base)
        conn = None
        try:
            conn = _sqlite_conn(base)
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "INSERT INTO sessions (sid, messages, ts, v) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(sid) DO UPDATE SET messages=excluded.messages, "
                    "ts=excluded.ts, v=excluded.v",
                    (s, json.dumps(msgs, ensure_ascii=False, default=str), time.time(), STORE_VERSION),
                )
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
            _chmod_sqlite(path)
            return path
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    path = session_path(s, base)
    d = os.path.dirname(path)
    _ensure_dir(d)
    with _SessionLock(path):
        if os.path.islink(path):
            raise ValueError("target is a symlink")
        return _save_file_unlocked(s, msgs, path)


def delete_session(sid, base=None):
    if sqlite_enabled():
        try:
            s = _validate_sid(sid)
            path = sqlite_path(base)
        except Exception:
            return False
        if not os.path.lexists(path) or os.path.islink(path):
            return False
        conn = None
        try:
            conn = _sqlite_conn(base)
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute("DELETE FROM sessions WHERE sid = ?", (s,))
                removed = cur.rowcount if cur.rowcount is not None else 0
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                return False
            return removed > 0
        except Exception:
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    try:
        path = session_path(sid, base)
    except Exception:
        return False
    if not os.path.lexists(path):
        return False
    if os.path.islink(path):
        return False
    try:
        d = os.path.dirname(path)
        if os.path.islink(d):
            return False
        with _SessionLock(path):
            if not os.path.isfile(path) or os.path.islink(path):
                return False
            os.unlink(path)
        return True
    except Exception:
        return False


def _save_many_sqlite(items, deleted, base):
    saved = 0
    failed = 0
    removed = 0
    errors = []
    conn = None
    try:
        path = sqlite_path(base)
        conn = _sqlite_conn(base)
        conn.execute("BEGIN IMMEDIATE")
        cap = _hist_max()
        for sid, msgs in items:
            try:
                s = _validate_sid(sid)
                if not isinstance(msgs, (list, tuple)):
                    raise ValueError("messages must be a list")
                m = list(msgs)
                if cap and cap > 0 and len(m) > cap:
                    m = m[-cap:]
                conn.execute(
                    "INSERT INTO sessions (sid, messages, ts, v) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(sid) DO UPDATE SET messages=excluded.messages, "
                    "ts=excluded.ts, v=excluded.v",
                    (s, json.dumps(m, ensure_ascii=False, default=str), time.time(), STORE_VERSION),
                )
                saved += 1
            except Exception as e:
                failed += 1
                errors.append({"sid": str(sid), "error": str(e)[:200]})
        for sid in (deleted or []):
            try:
                s = _validate_sid(sid)
                cur = conn.execute("DELETE FROM sessions WHERE sid = ?", (s,))
                if cur.rowcount and cur.rowcount > 0:
                    removed += 1
            except Exception as e:
                failed += 1
                errors.append({"sid": str(sid), "error": str(e)[:200]})
        conn.execute("COMMIT")
        _chmod_sqlite(path)
        return {
            "saved": saved,
            "deleted": removed,
            "failed": failed,
            "errors": errors,
        }
    except Exception:
        if conn is not None:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def save_many(sessions, deleted=None, base=None):
    saved = 0
    failed = 0
    removed = 0
    errors = []
    sessions = sessions or {}
    if isinstance(sessions, dict):
        items = list(sessions.items())
    else:
        items = []
    if sqlite_enabled():
        _res = _save_many_sqlite(items, deleted, base)
        if _res is not None:
            return _res
    for sid, msgs in items:
        try:
            save_session(sid, msgs, base=base)
            saved += 1
        except Exception as e:
            failed += 1
            errors.append({"sid": str(sid), "error": str(e)[:200]})
    for sid in (deleted or []):
        try:
            if delete_session(sid, base=base):
                removed += 1
        except Exception as e:
            failed += 1
            errors.append({"sid": str(sid), "error": str(e)[:200]})
    return {
        "saved": saved,
        "deleted": removed,
        "failed": failed,
        "errors": errors,
    }


def list_sids(base=None):
    return sorted(load_all(base=base).keys())


def _append_file(s, new_msgs, base):
    path = session_path(s, base)
    _ensure_dir(os.path.dirname(path))
    with _SessionLock(path):
        if os.path.islink(path):
            raise ValueError("target is a symlink")
        cur = []
        if os.path.lexists(path):
            try:
                obj = _read_json_file(path)
            except Exception:
                _quarantine(path)
                obj = None
            if isinstance(obj, dict) and obj.get("v") == STORE_VERSION:
                m = obj.get("messages")
                if isinstance(m, list):
                    cur = list(m)
        combined = cur + list(new_msgs)
        cap = _hist_max()
        if cap and cap > 0 and len(combined) > cap:
            combined = combined[-cap:]
        _write_atomic(path, {
            "v": STORE_VERSION,
            "sid": s,
            "messages": combined,
            "ts": time.time(),
        })
        return len(combined)


def append_messages(sid, msgs, base=None):
    s = _validate_sid(sid)
    if not isinstance(msgs, (list, tuple)):
        raise ValueError("messages must be a list")
    new = []
    for m in msgs:
        if not isinstance(m, dict):
            raise ValueError("messages must be dicts")
        new.append(m)
    if sqlite_enabled():
        path = sqlite_path(base)
        last_ex = None
        for attempt in range(8):
            conn = None
            try:
                conn = _sqlite_conn(base)
                conn.execute("BEGIN IMMEDIATE")
                try:
                    row = conn.execute(
                        "SELECT messages, v FROM sessions WHERE sid = ?", (s,)
                    ).fetchone()
                    cur = []
                    if row and row[1] == STORE_VERSION:
                        parsed = _parse_row_msgs(row[0])
                        if parsed is not None:
                            cur = parsed
                    combined = cur + new
                    cap = _hist_max()
                    if cap and cap > 0 and len(combined) > cap:
                        combined = combined[-cap:]
                    conn.execute(
                        "INSERT INTO sessions (sid, messages, ts, v) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT(sid) DO UPDATE SET messages=excluded.messages, "
                        "ts=excluded.ts, v=excluded.v",
                        (s, json.dumps(combined, ensure_ascii=False, default=str),
                         time.time(), STORE_VERSION),
                    )
                    conn.execute("COMMIT")
                except Exception:
                    try:
                        conn.execute("ROLLBACK")
                    except Exception:
                        pass
                    raise
                _chmod_sqlite(path)
                return len(combined)
            except sqlite3.OperationalError as ex:
                last_ex = ex
                msg = str(ex).lower()
                if ("locked" in msg or "busy" in msg) and attempt < 7:
                    time.sleep(0.02 * (attempt + 1))
                    continue
                raise
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
        if last_ex is not None:
            raise last_ex
    return _append_file(s, new, base)


def append_message(sid, msg, base=None):
    if not isinstance(msg, dict):
        raise ValueError("message must be a dict")
    return append_messages(sid, [msg], base=base)


def session_count(base=None):
    if sqlite_enabled():
        try:
            path = sqlite_path(base)
        except Exception:
            return 0
        if not os.path.lexists(path) or os.path.islink(path):
            return 0
        conn = None
        try:
            conn = _sqlite_conn(base)
            rows = conn.execute("SELECT messages, v FROM sessions").fetchall()
        except Exception:
            return 0
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        n = 0
        for raw, v in rows:
            if v == STORE_VERSION and _parse_row_msgs(raw) is not None:
                n += 1
        return n
    return len(load_all(base=base))


def db_stats(base=None):
    if not sqlite_enabled():
        mode = "dir" if dir_enabled() else "file"
        return {"ok": False, "mode": mode, "path": None, "sessions": 0,
                "bytes": 0, "wal": None}
    path = None
    try:
        path = sqlite_path(base)
        conn = _sqlite_conn(base)
        try:
            row = conn.execute("PRAGMA journal_mode").fetchone()
            jm = str(row[0] if row else "").strip().lower()
            rows = conn.execute("SELECT messages, v FROM sessions").fetchall()
        finally:
            try:
                conn.close()
            except Exception:
                pass
        n = 0
        for raw, v in rows:
            if v == STORE_VERSION and _parse_row_msgs(raw) is not None:
                n += 1
        size = os.path.getsize(path) if os.path.exists(path) else 0
        wal_size = 0
        try:
            if os.path.exists(path + "-wal"):
                wal_size = os.path.getsize(path + "-wal")
        except Exception:
            pass
        return {"ok": True, "mode": "sqlite", "path": path, "sessions": n,
                "bytes": size, "wal": jm, "wal_bytes": wal_size,
                "journal_mode": jm}
    except Exception as e:
        return {"ok": False, "mode": "sqlite", "path": path, "sessions": 0,
                "bytes": 0, "wal": None, "error": str(e)[:200]}


def migrate_from_monolith(legacy_path, base=None):
    res = {"saved": 0, "failed": 0, "skipped": 0, "errors": []}
    try:
        lp = os.path.abspath(os.path.expanduser(str(legacy_path)))
        if os.path.islink(lp):
            res["errors"].append("legacy path is a symlink")
            res["failed"] += 1
            return res
        if not os.path.isfile(lp):
            res["errors"].append("legacy file missing")
            return res
        with open(lp, "r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except Exception as e:
        res["errors"].append("legacy parse error: %s" % str(e)[:200])
        res["failed"] += 1
        return res
    if not isinstance(data, dict):
        res["errors"].append("legacy root is not a dict")
        res["failed"] += 1
        return res
    for sid, val in data.items():
        if isinstance(val, dict) and isinstance(val.get("messages"), list):
            val = val["messages"]
        if not isinstance(val, (list, tuple)):
            res["skipped"] += 1
            res["errors"].append({"sid": str(sid), "error": "unsupported value"})
            continue
        try:
            save_session(sid, list(val), base=base)
            res["saved"] += 1
        except Exception as e:
            res["failed"] += 1
            res["errors"].append({"sid": str(sid), "error": str(e)[:200]})
    return res


def _within(path, root):
    try:
        rp = os.path.realpath(path)
        rr = os.path.realpath(root)
        if rp == rr:
            return False
        return os.path.commonpath([rp, rr]) == rr
    except Exception:
        return False


def _safe_upload_sid(sid):
    s = _validate_sid(sid)
    if "/" in s or "\\" in s or s in (".", "..") or "\x00" in s:
        return None
    if os.path.basename(s) != s:
        return None
    return s


def cleanup_session_artifacts(sid, data_root=None):
    removed = []
    try:
        s = _validate_sid(sid)
    except Exception:
        return removed
    root = os.path.abspath(os.path.expanduser(str(data_root))) if data_root is not None else _data_root()
    if os.path.islink(root) and not os.path.isdir(root):
        return removed
    h = _sid_hash(s)
    cx_h = hashlib.sha256(("cx|" + s).encode("utf-8")).hexdigest()[:24]
    candidates = [
        os.path.join(root, "_rewind", h + ".jsonl"),
        os.path.join(root, "_compact_archive", h + ".jsonl"),
        os.path.join(root, "_compact_archive", cx_h + ".jsonl"),
    ]
    usid = _safe_upload_sid(s)
    if usid:
        candidates.append(os.path.join(root, "uploads", usid))
    for p in candidates:
        try:
            if not os.path.lexists(p):
                continue
            if os.path.islink(p):
                continue
            if not _within(p, root):
                continue
            # Also confirm each parent segment toward root is not a symlink escaping root.
            if os.path.realpath(os.path.dirname(p)) == os.path.realpath(root) or _within(os.path.dirname(p), root):
                pass
            else:
                continue
            if os.path.isdir(p):
                shutil.rmtree(p)
                removed.append(p)
            elif os.path.isfile(p):
                os.unlink(p)
                removed.append(p)
        except Exception:
            continue
    return removed
