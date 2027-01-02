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
import math
import os
import re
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
_MIGRATE_LOCK = threading.RLock()
_SQLITE_INIT_LOCK = threading.RLock()
FTS_VERSION = 1
_FTS_AVAIL = None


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


def _fts_available():
    """True when sqlite3 has FTS5 compiled in (cached; tests may monkeypatch)."""
    global _FTS_AVAIL
    if _FTS_AVAIL is not None:
        return _FTS_AVAIL
    try:
        c = sqlite3.connect(":memory:")
        try:
            c.execute("CREATE VIRTUAL TABLE _t USING fts5(x)")
        finally:
            c.close()
        _FTS_AVAIL = True
    except Exception:
        _FTS_AVAIL = False
    return _FTS_AVAIL


def _fts_init(conn):
    if not _fts_available():
        return False
    try:
        conn.execute(
            "CREATE VIRTUAL TABLE IF NOT EXISTS sessions_fts USING fts5("
            "sid UNINDEXED, msg_idx UNINDEXED, role UNINDEXED, content, "
            "tokenize='unicode61')"
        )
        return True
    except Exception:
        return False


def _fts_query(q):
    toks = re.findall(r"\w+", str(q or ""), re.UNICODE)
    if not toks:
        return None
    return " ".join('"' + t.replace('"', '""') + '"' for t in toks)


def _fts_sync_conn(conn, sid, msgs):
    if not _fts_available():
        return False
    try:
        conn.execute("DELETE FROM sessions_fts WHERE sid = ?", (str(sid),))
        rows = []
        for idx, m in enumerate(msgs or []):
            if not isinstance(m, dict):
                continue
            c = m.get("content")
            if isinstance(c, (dict, list)):
                try:
                    c = json.dumps(c, ensure_ascii=False, default=str)
                except Exception:
                    c = str(c)
            if not isinstance(c, str):
                c = str(c or "")
            c = c.strip()
            if not c:
                continue
            rows.append((str(sid), str(idx), str(m.get("role") or ""), c[:4000]))
        if rows:
            conn.executemany(
                "INSERT INTO sessions_fts (sid, msg_idx, role, content) VALUES (?, ?, ?, ?)",
                rows,
            )
        return True
    except Exception:
        return False


def _fts_delete_conn(conn, sid):
    if not _fts_available():
        return False
    try:
        conn.execute("DELETE FROM sessions_fts WHERE sid = ?", (str(sid),))
        return True
    except Exception:
        return False


def _fts_mark_dirty_conn(conn):
    """Invalidate FTS metadata so the next search rebuilds the index."""
    try:
        conn.execute("DELETE FROM meta WHERE key = 'fts_version'")
        return True
    except Exception:
        return False


def _fts_gen_conn(conn):
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'fts_gen'").fetchone()
        return int(row[0]) if row else 0
    except Exception:
        return 0


def _fts_bump_gen_conn(conn):
    """Monotonic write generation; lets backfill detect concurrent writers."""
    try:
        cur = _fts_gen_conn(conn)
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('fts_gen', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(cur + 1),),
        )
        return cur + 1
    except Exception:
        return None


_FTS_BUILD_TTL = 120.0


def _fts_lease_release(conn, lease_val):
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM meta WHERE key = 'fts_build' AND value = ?", (lease_val,))
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass


def _fts_backfill_conn(conn):
    """Build/rebuild FTS from sessions with a temporary lease and write-generation check.

    Returns True if the index is known fresh (or another process holds a live
    lease and the caller should fall back to LIKE). Returns False on failure or
    when a lease is held, so callers can safely use the LIKE fallback."""
    if not _fts_available():
        return False
    try:
        _fts_init(conn)
    except Exception:
        return False
    token = "%d:%s" % (os.getpid(), os.urandom(6).hex())
    for _attempt in range(2):
        try:
            row = conn.execute("SELECT value FROM meta WHERE key = 'fts_version'").fetchone()
            if row and str(row[0]) == str(FTS_VERSION):
                return True
        except Exception:
            return False
        now = time.time()
        lease_val = "%s|%.3f" % (token, now + _FTS_BUILD_TTL)
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT value FROM meta WHERE key = 'fts_version'").fetchone()
            if row and str(row[0]) == str(FTS_VERSION):
                conn.execute("COMMIT")
                return True
            lrow = conn.execute("SELECT value FROM meta WHERE key = 'fts_build'").fetchone()
            if lrow:
                try:
                    exp = float(str(lrow[0]).rsplit("|", 1)[1])
                except Exception:
                    exp = 0.0
                if exp > now:
                    conn.execute("COMMIT")
                    return False  # another builder; caller falls back to LIKE
            gen0 = _fts_gen_conn(conn)
            conn.execute("DELETE FROM sessions_fts")
            conn.execute(
                "INSERT INTO meta (key, value) VALUES ('fts_build', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (lease_val,),
            )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            return False
        last_rowid = 0
        ok = True
        while True:
            try:
                conn.execute("BEGIN IMMEDIATE")
                rows = conn.execute(
                    "SELECT rowid, sid, messages, v FROM sessions "
                    "WHERE rowid > ? ORDER BY rowid LIMIT 500",
                    (last_rowid,),
                ).fetchall()
                if not rows:
                    conn.execute("COMMIT")
                    break
                for rowid, sid, raw, v in rows:
                    try:
                        last_rowid = int(rowid)
                    except Exception:
                        last_rowid = last_rowid + 1
                    if v != STORE_VERSION or not isinstance(sid, str) or not sid:
                        continue
                    msgs = _parse_row_msgs(raw, sid)
                    if msgs is None:
                        continue
                    if not _fts_sync_conn(conn, sid, msgs):
                        raise RuntimeError("fts sync failed")
                conn.execute("COMMIT")
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                ok = False
                break
        if not ok:
            _fts_lease_release(conn, lease_val)
            return False
        try:
            conn.execute("BEGIN IMMEDIATE")
            lrow = conn.execute("SELECT value FROM meta WHERE key = 'fts_build'").fetchone()
            if not lrow or str(lrow[0]) != lease_val:
                conn.execute("COMMIT")
                return False
            gen1 = _fts_gen_conn(conn)
            if gen1 != gen0:
                conn.execute("COMMIT")
                _fts_lease_release(conn, lease_val)
                continue  # writer raced with us; rebuild once more
            conn.execute(
                "INSERT INTO meta (key, value) VALUES ('fts_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(FTS_VERSION),),
            )
            conn.execute("DELETE FROM meta WHERE key = 'fts_build' AND value = ?", (lease_val,))
            conn.execute("COMMIT")
            return True
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            _fts_lease_release(conn, lease_val)
            return False
    return False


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
        try:
            _fts_init(conn)
        except Exception:
            pass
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
                if not _fts_sync_conn(conn, s, msgs):
                    _fts_mark_dirty_conn(conn)
                _fts_bump_gen_conn(conn)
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
                if not _fts_delete_conn(conn, s):
                    _fts_mark_dirty_conn(conn)
                _fts_bump_gen_conn(conn)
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


def _session_ttl_s():
    raw = os.environ.get("GAMA_SESSION_TTL_S")
    if raw is None or str(raw).strip() == "":
        raw = os.environ.get("GAMA_SESSION_TTL")
    if raw is None or str(raw).strip() == "":
        days = os.environ.get("GAMA_SESSION_TTL_DAYS")
        if days is None or str(days).strip() == "":
            return 0.0
        try:
            return max(0.0, float(days) * 86400.0)
        except Exception:
            return 0.0
    try:
        v = float(raw)
        return v if v > 0 and math.isfinite(v) else 0.0
    except Exception:
        return 0.0


def prune_sessions(max_sessions=None, ttl_s=None, active_sids=None, base=None):
    """Prune SQLite session rows by TTL/cap.

    Active sessions are never dropped; ts<=0/missing are treated as newest
    (never TTL-expired, dropped last by cap). Deletes matching FTS rows in the
    same transaction and bumps fts_gen."""
    if not sqlite_enabled():
        return {"ok": False, "mode": "dir" if dir_enabled() else "file",
                "deleted": 0, "sids": [], "kept": 0, "errors": ["not sqlite mode"]}
    if max_sessions is None:
        try:
            cap = int(os.environ.get("GAMA_MAX_SESSIONS") or 2000)
        except Exception:
            cap = 2000
    else:
        try:
            cap = int(max_sessions)
        except Exception:
            cap = 2000
    cap = max(0, cap)
    if ttl_s is None:
        ttl = _session_ttl_s()
    else:
        try:
            ttl = max(0.0, float(ttl_s or 0.0))
        except Exception:
            ttl = 0.0
    if cap <= 0 and ttl <= 0:
        return {"ok": True, "mode": "sqlite", "deleted": 0, "sids": [], "kept": 0, "errors": []}
    try:
        path = sqlite_path(base)
    except Exception:
        return {"ok": False, "mode": "sqlite", "deleted": 0, "sids": [], "kept": 0,
                "errors": ["bad sqlite path"]}
    if not os.path.lexists(path) or os.path.islink(path):
        return {"ok": True, "mode": "sqlite", "deleted": 0, "sids": [], "kept": 0, "errors": []}
    conn = None
    try:
        conn = _sqlite_conn(base)
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT rowid, sid, ts, v, messages FROM sessions "
            "ORDER BY (CASE WHEN COALESCE(ts, 0) <= 0 THEN 1 ELSE 0 END), "
            "COALESCE(ts, 0) ASC, rowid ASC"
        ).fetchall()
        valid = []
        for rowid, sid, ts, v, raw in rows:
            if v != STORE_VERSION or not isinstance(sid, str) or not sid:
                continue
            if _parse_row_msgs(raw, sid) is None:
                continue
            try:
                ts_f = float(ts or 0.0)
            except Exception:
                ts_f = 0.0
            valid.append((sid, ts_f, rowid))
        active = {str(x) for x in (active_sids or ())}
        now = time.time()
        victims = []
        victim_sids = set()
        for sid, ts_f, _rowid in valid:
            if sid in active:
                continue
            if ts_f > 0 and ttl > 0 and (now - ts_f) > ttl:
                victims.append(sid)
                victim_sids.add(sid)
        if cap > 0:
            need = len(valid) - len(victim_sids) - cap
            if need > 0:
                cands = [(sid, ts_f, rowid) for sid, ts_f, rowid in valid
                         if sid not in active and sid not in victim_sids]
                cands.sort(key=lambda x: (1 if x[1] <= 0 else 0, x[1] if x[1] > 0 else 0.0, x[2]))
                for sid, _ts, _rowid in cands:
                    if need <= 0:
                        break
                    if sid in victim_sids:
                        continue
                    victims.append(sid)
                    victim_sids.add(sid)
                    need -= 1
        deleted = 0
        deleted_sids = []
        fts_failed = False
        for sid in victims:
            cur = conn.execute("DELETE FROM sessions WHERE sid = ?", (sid,))
            if cur.rowcount and cur.rowcount > 0:
                deleted += 1
                deleted_sids.append(sid)
            if not _fts_delete_conn(conn, sid):
                fts_failed = True
        if victims:
            if fts_failed:
                _fts_mark_dirty_conn(conn)
            _fts_bump_gen_conn(conn)
        conn.execute("COMMIT")
        _chmod_sqlite(path)
        _clean_root = os.path.dirname(os.path.abspath(path)) if base is not None else _data_root()
        for _vs in deleted_sids:
            try:
                cleanup_session_artifacts(_vs, data_root=_clean_root)
            except Exception:
                pass
        return {"ok": True, "mode": "sqlite", "deleted": deleted, "sids": deleted_sids,
                "kept": max(0, len(valid) - deleted), "errors": []}
    except Exception as e:
        if conn is not None:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
        return {"ok": False, "mode": "sqlite", "deleted": 0, "sids": [], "kept": 0,
                "errors": ["%s: %s" % (type(e).__name__, str(e)[:180])]}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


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
                if not _fts_sync_conn(conn, s, m):
                    _fts_mark_dirty_conn(conn)
                _fts_bump_gen_conn(conn)
                saved += 1
            except Exception as e:
                failed += 1
                errors.append({"sid": str(sid), "error": str(e)[:200]})
        for sid in (deleted or []):
            try:
                s = _validate_sid(sid)
                cur = conn.execute("DELETE FROM sessions WHERE sid = ?", (s,))
                if not _fts_delete_conn(conn, s):
                    _fts_mark_dirty_conn(conn)
                _fts_bump_gen_conn(conn)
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
                    if not _fts_sync_conn(conn, s, combined):
                        _fts_mark_dirty_conn(conn)
                    _fts_bump_gen_conn(conn)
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


def _message_text(m):
    if not isinstance(m, dict):
        return ""
    c = m.get("content")
    if isinstance(c, (dict, list)):
        try:
            c = json.dumps(c, ensure_ascii=False, default=str)
        except Exception:
            c = str(c)
    if not isinstance(c, str):
        c = str(c or "")
    return c


def _sid_batches(allowed, size=800):
    items = sorted({str(x) for x in allowed})
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _search_sessions_like(conn, q, limit, allowed_sids=None):
    ql = str(q or "").lower()
    if not ql:
        return []
    allowed = None if allowed_sids is None else {str(x) for x in allowed_sids}
    try:
        scan_max = int(os.environ.get("GAMA_SESSION_LIKE_SCAN_MAX", "1000") or 1000)
    except Exception:
        scan_max = 1000
    scan_max = max(1, scan_max)
    try:
        if allowed is None:
            rows = conn.execute(
                "SELECT sid, messages, v FROM sessions ORDER BY ts DESC LIMIT ?",
                (scan_max,),
            ).fetchall()
        elif len(allowed) <= 800:
            marks = ",".join("?" for _ in range(len(allowed)))
            rows = conn.execute(
                "SELECT sid, messages, v FROM sessions WHERE sid IN (%s) "
                "ORDER BY ts DESC LIMIT ?" % marks,
                sorted(allowed) + [scan_max],
            ).fetchall()
        else:
            collected = []
            for batch in _sid_batches(allowed):
                marks = ",".join("?" for _ in range(len(batch)))
                part = conn.execute(
                    "SELECT sid, messages, v, ts FROM sessions WHERE sid IN (%s) "
                    "ORDER BY ts DESC LIMIT ?" % marks,
                    batch + [scan_max],
                ).fetchall()
                collected.extend(part)
            collected.sort(key=lambda x: float(x[3] or 0), reverse=True)
            rows = [(sid, raw, v) for sid, raw, v, _ts in collected[:scan_max]]
    except Exception:
        return []
    out = []
    for sid, raw, v in rows:
        if v != STORE_VERSION or not isinstance(sid, str) or not sid:
            continue
        if allowed is not None and sid not in allowed:
            continue
        msgs = _parse_row_msgs(raw, sid)
        if not msgs:
            continue
        for idx, m in enumerate(msgs):
            c = _message_text(m)
            low = c.lower()
            pos = low.find(ql)
            if pos < 0:
                continue
            start = max(0, pos - 60)
            end = min(len(c), pos + len(str(q)) + 60)
            snip = ("..." if start else "") + c[start:end].replace("\n", " ") + ("..." if end < len(c) else "")
            out.append({"sid": sid, "msg_idx": idx, "role": str(m.get("role") or ""),
                        "snippet": snip[:400], "source": "like"})
            break
        if len(out) >= limit:
            break
    return out


def _fts_candidates(conn, fq, limit, allowed):
    if allowed is None:
        return conn.execute(
            "SELECT sid, MIN(rank) AS r FROM sessions_fts "
            "WHERE sessions_fts MATCH ? GROUP BY sid ORDER BY r LIMIT ?",
            (fq, limit),
        ).fetchall()
    best = {}
    batches = [sorted(allowed)] if len(allowed) <= 800 else list(_sid_batches(allowed))
    for batch in batches:
        marks = ",".join("?" for _ in range(len(batch)))
        rows = conn.execute(
            "SELECT sid, MIN(rank) AS r FROM sessions_fts "
            "WHERE sessions_fts MATCH ? AND sid IN (%s) GROUP BY sid ORDER BY r LIMIT ?" % marks,
            [fq] + batch + [limit],
        ).fetchall()
        for sid, r in rows:
            key = str(sid)
            try:
                rv = float(r)
            except Exception:
                rv = 0.0
            if key not in best or rv < best[key]:
                best[key] = rv
    return sorted(best.items(), key=lambda kv: kv[1])[:limit]


def search_sessions(q, limit=20, base=None, allowed_sids=None):
    """Search stored session message content in SQLite mode (FTS5 with LIKE fallback).

    Returns at most one best-ranked message hit per session. If ``allowed_sids``
    is supplied, only those sessions are considered (prevents foreign rows or
    one chatty session starving another user's results)."""
    try:
        limit = max(1, min(200, int(limit)))
    except (TypeError, ValueError):
        limit = 20
    query = str(q or "").strip()
    if not query or not sqlite_enabled():
        return []
    allowed = None
    if allowed_sids is not None:
        try:
            allowed = {str(x) for x in allowed_sids}
        except Exception:
            allowed = set()
        if not allowed:
            return []
    try:
        path = sqlite_path(base)
    except Exception:
        return []
    if not os.path.lexists(path) or os.path.islink(path):
        return []
    conn = None
    try:
        conn = _sqlite_conn(base)
        if not _fts_available():
            return _search_sessions_like(conn, query, limit, allowed_sids=allowed)
        if not _fts_backfill_conn(conn):
            return _search_sessions_like(conn, query, limit, allowed_sids=allowed)
        fq = _fts_query(query)
        if not fq:
            return _search_sessions_like(conn, query, limit, allowed_sids=allowed)
        out = []
        try:
            cand = _fts_candidates(conn, fq, limit, allowed)
            for sid, _r in cand[:limit]:
                row = conn.execute(
                    "SELECT msg_idx, role, snippet(sessions_fts, 3, '[', ']', '...', 12) "
                    "FROM sessions_fts WHERE sessions_fts MATCH ? AND sid = ? ORDER BY rank LIMIT 1",
                    (fq, sid),
                ).fetchone()
                if not row:
                    continue
                msg_idx, role, snip = row
                try:
                    mi = int(msg_idx)
                except Exception:
                    mi = 0
                out.append({"sid": str(sid), "msg_idx": mi, "role": str(role or ""),
                            "snippet": str(snip or "")[:400], "source": "fts"})
        except Exception:
            out = []
        if out:
            return out
        return _search_sessions_like(conn, query, limit, allowed_sids=allowed)
    except Exception:
        return []
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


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
        _mig = _migration_marker_get(base)
        return {"ok": True, "mode": "sqlite", "path": path, "sessions": n,
                "bytes": size, "wal": jm, "wal_bytes": wal_size,
                "journal_mode": jm, "legacy_migration": _mig}
    except Exception as e:
        return {"ok": False, "mode": "sqlite", "path": path, "sessions": 0,
                "bytes": 0, "wal": None, "error": str(e)[:200]}


def _migration_marker_get(base=None):
    try:
        if not sqlite_enabled():
            return None
        path = sqlite_path(base)
        if not os.path.lexists(path) or os.path.islink(path):
            return None
        conn = _sqlite_conn(base)
        try:
            row = conn.execute("SELECT value FROM meta WHERE key = 'legacy_migration'").fetchone()
        finally:
            conn.close()
        if row and row[0]:
            return json.loads(str(row[0]))
    except Exception:
        return None
    return None


def _migration_marker_set(value, base=None):
    try:
        if not sqlite_enabled():
            return False
        conn = _sqlite_conn(base)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO meta (key, value) VALUES ('legacy_migration', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (json.dumps(value, ensure_ascii=False, sort_keys=True),),
            )
            conn.execute("COMMIT")
            return True
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            return False
        finally:
            conn.close()
    except Exception:
        return False


def migration_status(base=None):
    m = _migration_marker_get(base)
    return {"ok": True, "migrated": bool(m), "marker": m or {}}


def migrate_from_monolith(legacy_path, base=None):
    res = {"saved": 0, "failed": 0, "skipped": 0, "errors": [], "migrated": False}
    with _MIGRATE_LOCK:
        try:
            lp = os.path.abspath(os.path.expanduser(str(legacy_path)))
            if os.path.islink(lp):
                res["errors"].append("legacy path is a symlink")
                res["failed"] += 1
                return res
            if not os.path.isfile(lp):
                res["errors"].append("legacy file missing")
                return res
            try:
                st = os.stat(lp)
                sig = {"source": lp, "size": int(st.st_size), "mtime_ns": int(st.st_mtime_ns)}
            except OSError:
                sig = {"source": lp, "size": 0, "mtime_ns": 0}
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
        if sqlite_enabled():
            conn = None
            try:
                conn = _sqlite_conn(base)
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT value FROM meta WHERE key = 'legacy_migration'").fetchone()
                if row and row[0]:
                    try:
                        marker2 = json.loads(str(row[0]))
                    except Exception:
                        marker2 = {}
                    if isinstance(marker2, dict) and marker2.get("source") == lp:
                        conn.execute("ROLLBACK")
                        res["already"] = True
                        res["migrated"] = True
                        res["marker"] = marker2
                        return res
                hist_cap = _hist_max()
                fts_failed = False
                for sid, val in data.items():
                    if isinstance(val, dict) and isinstance(val.get("messages"), list):
                        val = val["messages"]
                    if not isinstance(val, (list, tuple)):
                        res["skipped"] += 1
                        res["errors"].append({"sid": str(sid), "error": "unsupported value"})
                        continue
                    try:
                        s_x = _validate_sid(sid)
                        msgs_x = list(val)
                        if hist_cap and hist_cap > 0 and len(msgs_x) > hist_cap:
                            msgs_x = msgs_x[-hist_cap:]
                        conn.execute(
                            "INSERT INTO sessions (sid, messages, ts, v) VALUES (?, ?, ?, ?) "
                            "ON CONFLICT(sid) DO UPDATE SET messages=excluded.messages, "
                            "ts=excluded.ts, v=excluded.v",
                            (s_x, json.dumps(msgs_x, ensure_ascii=False, default=str),
                             time.time(), STORE_VERSION),
                        )
                        if not _fts_sync_conn(conn, s_x, msgs_x):
                            fts_failed = True
                            _fts_mark_dirty_conn(conn)
                        res["saved"] += 1
                    except Exception as e:
                        res["failed"] += 1
                        res["errors"].append({"sid": str(sid), "error": str(e)[:200]})
                if res["saved"]:
                    if fts_failed:
                        _fts_mark_dirty_conn(conn)
                    _fts_bump_gen_conn(conn)
                marker = dict(sig)
                marker.update({"ts": time.time(), "saved": res.get("saved", 0),
                               "skipped": res.get("skipped", 0)})
                if res.get("failed", 0) == 0:
                    conn.execute(
                        "INSERT INTO meta (key, value) VALUES ('legacy_migration', ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (json.dumps(marker, ensure_ascii=False, sort_keys=True),),
                    )
                    res["marker"] = marker
                conn.execute("COMMIT")
                res["migrated"] = bool(res.get("failed", 0) == 0)
                return res
            except Exception as e:
                if conn is not None:
                    try:
                        conn.execute("ROLLBACK")
                    except Exception:
                        pass
                res["failed"] += 1
                res["errors"].append("sqlite migration: %s" % str(e)[:200])
                return res
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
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
        res["migrated"] = bool(res.get("failed", 0) == 0)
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
