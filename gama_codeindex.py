#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_codeindex — semantic (embed) / lexical code index.

index_repo(path, max_files=500)  -> scans .py/.js/.ts/.tsx/.go/.rs/.md, chunks by tree-sitter def/class (regex fallback)
                                    boundaries (~800 chars), writes to SQLite
                                    /tmp/gama_work/codeindex.db (chunks + meta).
search(path, query, k=10, db_path=None, include=None, exclude=None,
       symbol=None)
                                  -> top-k [{file, line, symbol, snippet, score,
                                     mode}]; include/exclude = glob by
                                     relative path, symbol = substring.
stats(db_path=None)               -> {ok, chunks, files, db_bytes, mode}.
prune(db_path=None, keep_files=0, max_db_mb=200)
                                  -> deletes chunks of files missing on disk;
                                     VACUUM if DB > max_db_mb.

CORRUPTION: the index is a CACHE. If the DB is not a valid SQLite (bad magic or
corrupted internals), it is automatically moved to `<db>.corrupt_<ts>` and a new
base is created. Therefore index_repo/search/stats/prune never throw due to a
corrupted DB file; stats/index_repo then return "recovered"/"quarantined".

CLI:
  python3 gama_codeindex.py stats [--db DB] [--json]
  python3 gama_codeindex.py prune [--db DB] [--keep N] [--max-mb M] [--json]
  python3 gama_codeindex.py search <q> [--path DIR] [--db DB] [-k N] [--json]

Embed: localhost POST http://127.0.0.1:8064/embed or DeepInfra OpenAI-compat
endpoint (see GAMA_CODEINDEX_EMBED_URL / GAMA_CODEINDEX_EMBED_HOSTS /
GAMA_CODEINDEX_EMBED_ALLOW); if the service is down -> LEXICAL fallback (TF +
substring bonus), the index works WITHOUT network. Vectors are stored in chunks.vec (JSON),
search mixes 0.7*cos + 0.3*lex_norm when vectors exist. DeepInfra: Bearer
DEEPINFRA_API_KEY, model GAMA_CODEINDEX_EMBED_MODEL, batch <= 32.
Full incr. reindex by mtime (new/modified files).
Does NOT touch gama_harness.py.
"""
import atexit
import contextlib
import fnmatch
import hashlib
import json
import math
import os
import re
import sqlite3
import stat as _stat
import struct
import threading
import time
import urllib.request
from urllib.parse import urlsplit

DB_PATH = os.environ.get("GAMA_CODEINDEX_DB", "/var/lib/gama/codeindex.db")
_DEFAULT_PER_REPO_DIR = "/var/lib/gama/codeindex"


def _env_truthy(name):
    return str(os.environ.get(name) or "").strip().lower() in ("1", "true", "yes", "on")


def resolve_db_path(root=None, db_path=None):
    """Resolve code-index DB path.

    Precedence: explicit db_path -> GAMA_CODEINDEX_DB -> per-repo DB
    (GAMA_CODEINDEX_DIR set or GAMA_CODEINDEX_PER_REPO=1; dir/sha1(realpath(root))[:16].db)
    -> legacy DB_PATH (which captures GAMA_CODEINDEX_DB at import time). The index is a
    disposable cache: switching to per-repo starts empty until the next index_repo."""
    if db_path:
        return str(db_path)
    if root and (_env_truthy("GAMA_CODEINDEX_PER_REPO") or str(os.environ.get("GAMA_CODEINDEX_DIR") or "").strip()):
        try:
            root_abs = os.path.abspath(str(root))
            try:
                key = os.path.realpath(root_abs)
            except Exception:
                key = root_abs
            h = hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:16]
            base = str(os.environ.get("GAMA_CODEINDEX_DIR") or "").strip() or _DEFAULT_PER_REPO_DIR
            return os.path.join(os.path.abspath(os.path.expanduser(base)), h + ".db")
        except Exception:
            pass
    return DB_PATH
EMBED_URL = os.environ.get("GAMA_CODEINDEX_EMBED_URL", "http://127.0.0.1:8064/embed")
EMBED_TIMEOUT = float(os.environ.get("GAMA_CODEINDEX_EMBED_TIMEOUT", "10"))
EMBED_BATCH = 32
EMBED_MODEL_DEFAULT = "Qwen/Qwen3-Embedding-8B"
EMBED_DEFAULT_HOSTS = "api.deepinfra.com"
# SSRF guard: embed POST smije ici na localhost + hostove iz GAMA_CODEINDEX_EMBED_HOSTS
# (osim uz eksplicitni GAMA_CODEINDEX_EMBED_ALLOW=1).
EMBED_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
EXTS = (".py", ".pyi", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".go", ".rs", ".md")
MAX_CHUNK = 800
CHUNKER_VERSION = 2
MAX_FILES = int(os.environ.get("GAMA_CODEINDEX_MAX_FILES", "0") or 0)
SKIP_DIRS = {"__pycache__", "node_modules", ".git", ".venv", "venv", "dist", "build"}
BUSY_TIMEOUT_S = float(os.environ.get("GAMA_CODEINDEX_BUSY_TIMEOUT", "10") or 10)
_DB_OPEN_LOCK = threading.RLock()
_WRITE_LOCK = threading.RLock()
_FRESH_LOCK = threading.Lock()
_WATCH_LOCK = threading.Lock()
_WATCHERS = {}
_ATEXIT_REGISTERED = False

_BOUNDARY = re.compile(
    r"^\s*(?:def\s+\w+|class\s+\w+|async\s+def\s+\w+|function\s+\w+|"
    r"export\s+(?:function|class|interface|type|const)\s+\w+|interface\s+\w+|"
    r"type\s+\w+\s*=|#{1,4}\s+\S)"
)
_SYMBOL_PY = re.compile(
    r"^\s*(?:async\s+)?def\s+(\w+)|^\s*class\s+(\w+)|^\s*function\s+(\w+)|"
    r"^\s*export\s+(?:function|class|interface|type)\s+(\w+)|^\s*interface\s+(\w+)",
    re.M,
)
_HEAD = re.compile(r"^#{1,4}\s+(.+)$", re.M)
_TOKEN = re.compile(r"\w{3,}", re.UNICODE)


# --------------------------------------------------------------------- db ----
SQLITE_MAGIC = b"SQLite format 3\x00"


def _canon_root(path):
    try:
        return os.path.realpath(os.path.abspath(str(path)))
    except Exception:
        return os.path.abspath(str(path))


def _looks_like_sqlite(path):
    """Quick magic header check. Empty file = valid new base (SQLite
    treats a 0-byte file as an empty base) -> True. If it cannot be read,
    leave it to sqlite3 to decide (True)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(16)
    except OSError:
        return True
    if head == b"":
        return True
    return head == SQLITE_MAGIC


def _quarantine_db(db):
    """Move the corrupted DB to `<db>.corrupt_<ts>` and return the new path.
    Returns None if the move is not possible."""
    ts = time.strftime("%Y%m%d_%H%M%S")
    target = "%s.corrupt_%s" % (db, ts)
    base = target
    n = 1
    while os.path.exists(target):
        target = "%s_%d" % (base, n)
        n += 1
    try:
        os.replace(db, target)
    except OSError:
        return None
    for suf in ("-journal", "-wal", "-shm"):
        src = db + suf
        if os.path.exists(src):
            with contextlib.suppress(OSError):
                os.replace(src, target + suf)
    return target


def _init_schema(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS chunks("
        "id INTEGER PRIMARY KEY, file TEXT, line INTEGER, symbol TEXT,"
        "text TEXT, mtime REAL, vec BLOB)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_file ON chunks(file)")
    conn.execute("CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT)")


_INTEGRITY_LOCK = threading.Lock()
_INTEGRITY_OK = {}


def _db_file_sig(db):
    try:
        st = os.stat(db)
        return (int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return None


def _integrity_cached(db):
    sig = _db_file_sig(db)
    if sig is None:
        return False
    with _INTEGRITY_LOCK:
        return _INTEGRITY_OK.get(os.path.abspath(db)) == sig


def _integrity_mark(db):
    sig = _db_file_sig(db)
    if sig is not None:
        with _INTEGRITY_LOCK:
            _INTEGRITY_OK[os.path.abspath(db)] = sig


def _integrity_ok(conn):
    try:
        rows = conn.execute("PRAGMA quick_check(1)").fetchall()
        return bool(rows) and str(rows[0][0]).lower() == "ok"
    except sqlite3.OperationalError as e:
        msg = str(e).lower()
        if "locked" in msg or "busy" in msg:
            raise
        return False


def _connect_ex(db_path=None):
    """Return (conn, quarantined_path|None).

    Corruption policy: the index is a CACHE, so an invalid DB is automatically
    moved to `<db>.corrupt_<ts>` and a new base is created. Thus index_repo/
    search/stats never fail due to a corrupted file."""
    db = db_path or DB_PATH
    timeout = max(0.1, float(BUSY_TIMEOUT_S))
    with _DB_OPEN_LOCK:
        d = os.path.dirname(db)
        if d:
            os.makedirs(d, exist_ok=True)
        quarantined = None
        if os.path.exists(db) and not _looks_like_sqlite(db):
            quarantined = _quarantine_db(db)
        conn = sqlite3.connect(db, timeout=timeout)
        try:
            with contextlib.suppress(Exception):
                conn.execute("PRAGMA busy_timeout=%d" % int(timeout * 1000))
            try:
                _init_schema(conn)
                if not _integrity_cached(db):
                    if not _integrity_ok(conn):
                        raise sqlite3.DatabaseError("integrity check failed")
                    _integrity_mark(db)
            except sqlite3.DatabaseError as e:
                _msg = str(e).lower()
                if "locked" in _msg or "busy" in _msg:
                    raise
                with contextlib.suppress(Exception):
                    conn.close()
                quarantined = _quarantine_db(db) or quarantined
                conn = sqlite3.connect(db, timeout=timeout)
                with contextlib.suppress(Exception):
                    conn.execute("PRAGMA busy_timeout=%d" % int(timeout * 1000))
                _init_schema(conn)
            return conn, quarantined
        except Exception:
            with contextlib.suppress(Exception):
                conn.close()
            raise


def _connect(db_path=None):
    conn, _ = _connect_ex(db_path)
    return conn


def _meta_get(conn, key, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def _meta_set(conn, key, value):
    conn.execute("DELETE FROM meta WHERE key=?", (key,))
    conn.execute("INSERT INTO meta(key, value) VALUES(?, ?)", (key, str(value)))


def _forced_mode():
    v = os.environ.get("GAMA_CODEINDEX_MODE", "").strip().lower()
    return v if v in ("embed", "lexical") else None


# ----------------------------------------------------------------- embed ----
def _parse_embed(data, n):
    if isinstance(data, dict):
        for key in ("embeddings", "vectors", "data", "results", "output"):
            if key in data:
                data = data[key]
                break
        else:
            for key in ("embedding", "vector"):
                if key in data:
                    data = [data[key]]
                    break
    if isinstance(data, list) and data and isinstance(data[0], dict):
        items = []
        for i, d in enumerate(data):
            emb = d.get("embedding")
            if emb is None:
                emb = d.get("vector")
            idx = d.get("index")
            items.append((idx if isinstance(idx, int) else i, emb))
        items.sort(key=lambda x: x[0])
        data = [emb for _, emb in items]
    if isinstance(data, list) and data and isinstance(data[0], (int, float)):
        data = [data]
    if not isinstance(data, list) or not data:
        raise ValueError("lose formatirana embedding")
    return data[:n]


def _embed_hosts():
    """Allowed NON-local hosts. Env GAMA_CODEINDEX_EMBED_HOSTS (comma);
    if not set -> default "api.deepinfra.com"."""
    raw = os.environ.get("GAMA_CODEINDEX_EMBED_HOSTS")
    if raw is None:
        raw = EMBED_DEFAULT_HOSTS
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def _embed_url_ok(url):
    """SSRF guard for the embed endpoint.

    ONLY http/https to localhost (127.0.0.1, localhost, ::1) and to
    hosts from GAMA_CODEINDEX_EMBED_HOSTS (default api.deepinfra.com) are allowed.
    With GAMA_CODEINDEX_EMBED_ALLOW=1 any host is allowed, but still only
    http/https. Never makes a network call.
    """
    try:
        parts = urlsplit(url or "")
    except Exception:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if os.environ.get("GAMA_CODEINDEX_EMBED_ALLOW", "").strip() == "1":
        return True
    host = (parts.hostname or "").strip().lower()
    return host in EMBED_LOCAL_HOSTS or host in _embed_hosts()


def _embed_batch(texts, target, timeout):
    """Jedan HTTP POST (<= EMBED_BATCH tekstova). DeepInfra = OpenAI-compat
    {"model","input"} + Bearer; lokalni servis = {"texts"}."""
    deep = "deepinfra" in target.lower()
    if deep:
        model = os.environ.get("GAMA_CODEINDEX_EMBED_MODEL") or EMBED_MODEL_DEFAULT
        payload_obj = {"model": model, "input": texts}
    else:
        payload_obj = {"texts": texts}
    headers = {"Content-Type": "application/json"}
    if deep:
        key = os.environ.get("DEEPINFRA_API_KEY")
        if key:
            headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(
        target,
        data=json.dumps(payload_obj).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return _parse_embed(data, len(texts))


def _embed(texts, timeout=None, url=None):
    """Return a list of vectors (same order as texts) or None if the host is not
    allowed. Splits into batches of EMBED_BATCH (32)."""
    target = url or EMBED_URL
    if not _embed_url_ok(target):
        return None
    if not texts:
        return []
    timeout = EMBED_TIMEOUT if timeout is None else timeout
    out = []
    for i in range(0, len(texts), EMBED_BATCH):
        out.extend(_embed_batch(texts[i:i + EMBED_BATCH], target, timeout))
    return out[:len(texts)]


def _probe_embed(url=None):
    try:
        vecs = _embed(["gama"], url=url)
        if vecs and vecs[0]:
            return vecs[0]
    except Exception:
        pass
    return None


def _pack_vec(vec):
    """VEC_BLOB_V1: float32 BLOB (5x manji DB od JSON-a)."""
    try:
        return struct.pack("<%df" % len(vec), *[float(x) for x in vec])
    except Exception:
        return None


def _unpack_vec(raw):
    """Cita i BLOB (novo) i JSON string (stari indeks)."""
    if raw is None:
        return None
    if isinstance(raw, (bytes, bytearray)):
        try:
            n = len(raw) // 4
            return list(struct.unpack("<%df" % n, bytes(raw)[:n * 4]))
        except Exception:
            return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _cos(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


# -------------------------------------------------------------- chunking ----
def _split_text_lines(text):
    """Split only on newline (tree-sitter row semantics; avoids splitlines splits on \\f/\\u2028)."""
    lines = str(text or "").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _chunk_file(text, max_chars=MAX_CHUNK):
    """Return [(line, text)] — new boundaries at def/class/function/heading,
    hard-split if a piece is > max_chars."""
    lines = _split_text_lines(text)
    parts = []
    cur, start = [], 1
    for i, ln in enumerate(lines, 1):
        if _BOUNDARY.match(ln) and cur:
            parts.append((start, "\n".join(cur)))
            cur, start = [], i
        cur.append(ln)
    if cur:
        parts.append((start, "\n".join(cur)))

    out = []
    for start, body in parts:
        if len(body) <= max_chars:
            out.append((start, body))
            continue
        buf, ln0 = [], start
        acc = 0
        for j, ln in enumerate(_split_text_lines(body)):
            if buf and acc + len(ln) + 1 > max_chars:
                out.append((ln0, "\n".join(buf)))
                ln0 = start + j
                buf, acc = [], 0
            buf.append(ln)
            acc += len(ln) + 1
        if buf:
            out.append((ln0, "\n".join(buf)))
    return out


def _symbol(body, path):
    m = _SYMBOL_PY.search(body)
    if m:
        return next(g for g in m.groups() if g)
    m = _HEAD.search(body)
    if m:
        return m.group(1).strip()[:60]
    return os.path.basename(path)


def _chunk_file_ts(text, path, max_chars=MAX_CHUNK):
    """Tree-sitter based chunks [(line, body, symbol)] or None if parser unavailable."""
    try:
        from gama_core.integrations import code_ts as _code_ts
        defs = _code_ts.extract_definitions(text, path)
    except Exception:
        defs = None
    if defs is None:
        return None
    lines = _split_text_lines(text)
    if not lines:
        return []
    base = os.path.basename(path)
    starts = {1: base}
    for d in defs:
        if not isinstance(d, dict):
            continue
        try:
            ln = int(d.get("line") or 0)
        except Exception:
            continue
        if ln < 1 or ln > len(lines):
            continue
        nm = str(d.get("name") or "").strip()[:80]
        if ln not in starts:
            starts[ln] = nm or base
        elif starts.get(ln) == base and nm:
            starts[ln] = nm
        elif nm and nm not in str(starts.get(ln) or "").split("/"):
            # keep multiple same-line definitions findable (e.g. minified JS)
            starts[ln] = (str(starts.get(ln) or base) + "/" + nm)[:120]
    ordered = sorted(starts)
    parts = []
    for i, st in enumerate(ordered):
        en = ordered[i + 1] - 1 if i + 1 < len(ordered) else len(lines)
        if en < st:
            continue
        body = "\n".join(lines[st - 1:en])
        sym = starts.get(st) or base
        if len(body) <= max_chars:
            parts.append((st, body, sym))
            continue
        buf, ln0, acc = [], st, 0
        for j, ln in enumerate(_split_text_lines(body)):
            if buf and acc + len(ln) + 1 > max_chars:
                parts.append((ln0, "\n".join(buf), sym))
                ln0 = st + j
                buf, acc = [], 0
            buf.append(ln)
            acc += len(ln) + 1
        if buf:
            parts.append((ln0, "\n".join(buf), sym))
    return parts


def _chunk_file_auto(text, path, max_chars=MAX_CHUNK):
    try:
        ts_chunks = _chunk_file_ts(text, path, max_chars)
    except Exception:
        ts_chunks = None
    if ts_chunks is not None:
        return ts_chunks
    return [(ln, body, _symbol(body, path)) for ln, body in _chunk_file(text, max_chars)]


def _resolve_max_files(max_files):
    """Resolve max_files: None -> env/default (0 = unlimited), positive -> cap."""
    if max_files is None:
        raw = os.environ.get("GAMA_CODEINDEX_MAX_FILES")
        if raw is None or str(raw).strip() == "":
            max_files = MAX_FILES
        else:
            try:
                max_files = int(raw)
            except (TypeError, ValueError):
                max_files = 0
    try:
        limit = int(max_files or 0)
    except (TypeError, ValueError):
        limit = 0
    return max(0, limit)


def _iter_files(root, max_files=None):
    limit = _resolve_max_files(max_files)
    try:
        from gama_core.integrations.path_ignore import walk_files
        return walk_files(
            root, exts=EXTS, skip_dirs=SKIP_DIRS, max_files=limit,
            use_gitignore=True, skip_hidden_dirs=True, skip_hidden_files=True,
        )
    except Exception:
        # Fallback if the helper is unavailable: legacy os.walk behavior.
        out = []
        try:
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [
                    d for d in sorted(dirnames)
                    if d not in SKIP_DIRS and not d.startswith(".")
                ]
                for fn in sorted(filenames):
                    if not fn.startswith(".") and fn.endswith(EXTS):
                        out.append(os.path.join(dirpath, fn))
                        if limit > 0 and len(out) >= limit:
                            return out
        except Exception:
            return []
        return out


def _safe_file(path):
    try:
        return bool(path) and not os.path.islink(path) and os.path.isfile(path)
    except OSError:
        return False


def _index_one(conn, f, mt, mode, url):
    """Read/chunk one file (O_NOFOLLOW) and replace its chunks; returns count or None."""
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(f, flags)
        except OSError:
            return None
        try:
            if not _stat.S_ISREG(os.fstat(fd).st_mode):
                return None
            with os.fdopen(fd, "r", encoding="utf-8", errors="replace") as fh:
                fd = -1
                text = fh.read()
        finally:
            if fd >= 0:
                with contextlib.suppress(OSError):
                    os.close(fd)
    except OSError:
        return None
    chunks = _chunk_file_auto(text, f)
    vecs = None
    if mode == "embed" and chunks:
        try:
            vecs = _embed([b for _ln, b, _sym in chunks], url=url)
        except Exception:
            vecs = None
    conn.execute("DELETE FROM chunks WHERE file=?", (f,))
    for i, (ln, body, sym) in enumerate(chunks):
        vecj = _pack_vec(vecs[i]) if vecs and i < len(vecs) else None
        conn.execute(
            "INSERT INTO chunks(file, line, symbol, text, mtime, vec)"
            " VALUES(?, ?, ?, ?, ?, ?)",
            (f, ln, sym, body, mt, vecj),
        )
    conn.commit()
    return len(chunks)


# ------------------------------------------------------------ index_repo ----
def index_repo(path, max_files=None, db_path=None, embed_url=None):
    """Scans `path` and fills/incrementally refreshes the SQLite index.

    max_files=None -> GAMA_CODEINDEX_MAX_FILES/default (0 = unlimited);
    positive value keeps the legacy cap. Returns {ok, files, new, skipped,
    removed, chunks, mode, db, max_files, capped[, recovered, quarantined]}.
    If the DB is corrupted, it is automatically moved to `<db>.corrupt_<ts>`
    and a new index is created (the index is a cache); never throws."""
    if path is None or (isinstance(path, str) and not path.strip()):
        return {"ok": False, "err": "path is required"}
    root = _canon_root(path)
    url = embed_url or EMBED_URL
    limit = _resolve_max_files(max_files)
    db = resolve_db_path(root, db_path)
    with _WRITE_LOCK:
        try:
            conn, quarantined = _connect_ex(db)
            try:
                forced = _forced_mode()
                if forced == "lexical":
                    vec_probe, mode = None, "lexical"
                else:
                    vec_probe = _probe_embed(url)
                    if vec_probe is not None:
                        mode = "embed"
                        _meta_set(conn, "embed_dim", len(vec_probe))
                    else:
                        mode = _meta_get(conn, "mode", "lexical")

                files = [f for f in _iter_files(root, limit) if _safe_file(f)]
                capped = bool(limit > 0 and len(files) >= limit)
                existing = dict(conn.execute("SELECT file, MAX(mtime) FROM chunks GROUP BY file"))
                force_all = str(_meta_get(conn, "chunker_version", "") or "") != str(CHUNKER_VERSION)
                seen = set()
                n_new = n_skip = 0

                for f in files:
                    seen.add(f)
                    try:
                        mt = os.path.getmtime(f)
                    except OSError:
                        continue
                    if (not force_all) and f in existing and abs(existing[f] - mt) < 1e-3:
                        n_skip += 1
                        continue
                    if _index_one(conn, f, mt, mode, url) is None:
                        continue
                    n_new += 1

                n_removed = 0
                for f in list(existing):
                    if f.startswith(root + os.sep) and f not in seen:
                        conn.execute("DELETE FROM chunks WHERE file=?", (f,))
                        n_removed += 1

                _meta_set(conn, "mode", mode)
                _meta_set(conn, "chunker_version", CHUNKER_VERSION)
                _meta_set(conn, "indexed_at", time.time())
                _meta_set(conn, "root", root)
                conn.commit()
                total = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            finally:
                with contextlib.suppress(Exception):
                    conn.close()
            out = {
                "ok": True,
                "files": len(files),
                "new": n_new,
                "skipped": n_skip,
                "removed": n_removed,
                "chunks": total,
                "mode": mode,
                "db": db,
                "max_files": limit,
                "capped": capped,
            }
            if quarantined:
                out["recovered"] = True
                out["quarantined"] = quarantined
            return out
        except sqlite3.DatabaseError as e:
            return {"ok": False, "err": "db corrupt: %s: %s" % (type(e).__name__, e)}
        except Exception as e:
            return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}


def update_file(path, db_path=None, embed_url=None, root=None):
    """Incrementally update/delete the index entry for one file (fail-open)."""
    if not isinstance(path, str) or not path.strip():
        return {"ok": False, "err": "path is required"}
    raw_abs = os.path.abspath(path)
    if os.path.islink(raw_abs):
        return {"ok": False, "err": "symlink skipped", "file": raw_abs}
    absf = os.path.realpath(raw_abs)
    db = resolve_db_path(root, db_path)
    root_abs = None
    if root is not None and str(root).strip():
        root_abs = _canon_root(str(root))
        try:
            rp = os.path.realpath(absf)
            rr = os.path.realpath(root_abs)
            if not rp.startswith(rr + os.sep):
                return {"ok": False, "err": "outside root", "file": absf}
        except Exception:
            return {"ok": False, "err": "outside root", "file": absf}
    if os.path.isdir(absf):
        return {"ok": False, "err": "not a regular file", "file": absf}
    if not os.path.isfile(absf):
        if not os.path.exists(db):
            return {"ok": True, "file": absf, "removed": True, "removed_chunks": 0,
                    "chunks": 0, "db": db, "root": root_abs}
        with _WRITE_LOCK:
            conn = None
            try:
                conn, quarantined = _connect_ex(db)
                cur = conn.execute("DELETE FROM chunks WHERE file=?", (absf,))
                removed_chunks = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
                conn.commit()
                out = {"ok": True, "file": absf, "removed": True,
                       "removed_chunks": removed_chunks, "chunks": 0, "db": db}
                if quarantined:
                    out["recovered"] = True
                    out["quarantined"] = quarantined
                if root_abs:
                    out["root"] = root_abs
                return out
            except Exception as e:
                return {"ok": False, "err": "%s: %s" % (type(e).__name__, e), "file": absf}
            finally:
                if conn is not None:
                    with contextlib.suppress(Exception):
                        conn.close()
    if os.path.splitext(absf)[1].lower() not in EXTS:
        return {"ok": True, "file": absf, "skipped": True, "reason": "unsupported_ext",
                "chunks": 0, "db": db, "root": root_abs}
    url = embed_url or EMBED_URL
    with _WRITE_LOCK:
        conn = None
        try:
            conn, quarantined = _connect_ex(db)
            mode = _forced_mode() or _meta_get(conn, "mode", "lexical")
            try:
                mt = os.path.getmtime(absf)
            except OSError:
                return {"ok": False, "err": "stat failed", "file": absf}
            if _index_one(conn, absf, mt, mode, url) is None:
                return {"ok": False, "err": "read failed", "file": absf}
            n = conn.execute("SELECT COUNT(*) FROM chunks WHERE file=?", (absf,)).fetchone()[0]
            out = {"ok": True, "file": absf, "new": 1, "chunks": n, "mode": mode, "db": db}
            if root_abs:
                out["root"] = root_abs
            if quarantined:
                out["recovered"] = True
                out["quarantined"] = quarantined
            return out
        except Exception as e:
            return {"ok": False, "err": "%s: %s" % (type(e).__name__, e), "file": absf}
        finally:
            if conn is not None:
                with contextlib.suppress(Exception):
                    conn.close()


def _fresh_state(db, root_abs, interval):
    """Return {fresh, reason, age_s, indexed_at} for quick freshness check."""
    if not os.path.exists(db) or not _looks_like_sqlite(db):
        return {"fresh": False, "reason": "db_missing", "age_s": None, "indexed_at": 0.0}
    try:
        conn = sqlite3.connect(db, timeout=min(max(0.1, float(BUSY_TIMEOUT_S)), 2.0))
        try:
            rows = dict(conn.execute(
                "SELECT key, value FROM meta WHERE key IN ('root', 'indexed_at')").fetchall())
        finally:
            with contextlib.suppress(Exception):
                conn.close()
    except Exception:
        return {"fresh": False, "reason": "stale", "age_s": None, "indexed_at": 0.0}
    meta_root = str(rows.get("root") or "")
    indexed_at = _meta_float(rows.get("indexed_at"), 0.0)
    if meta_root and meta_root != root_abs:
        return {"fresh": False, "reason": "root_changed", "age_s": None, "indexed_at": indexed_at}
    if indexed_at <= 0:
        return {"fresh": False, "reason": "never", "age_s": None, "indexed_at": 0.0}
    age = max(0.0, time.time() - indexed_at)
    if interval > 0 and age < interval:
        return {"fresh": True, "reason": "fresh", "age_s": round(age, 2), "indexed_at": indexed_at}
    return {"fresh": False, "reason": "stale", "age_s": round(age, 2), "indexed_at": indexed_at}


def ensure_fresh(root, interval_s=60, db_path=None, embed_url=None, max_files=None):
    """Refresh the index only when missing/stale; fast path uses meta only."""
    if not isinstance(root, str) or not root.strip():
        return {"ok": False, "err": "path is required", "refreshed": False}
    root_abs = _canon_root(root)
    if not os.path.isdir(root_abs):
        return {"ok": False, "err": "path is not a directory", "refreshed": False,
                "root": root_abs}
    db = resolve_db_path(root_abs, db_path)
    try:
        interval = max(0.0, float(interval_s))
    except Exception:
        interval = 60.0
    st = _fresh_state(db, root_abs, interval)
    if st.get("fresh"):
        return {"ok": True, "refreshed": False, "fresh": True, "reason": "fresh",
                "root": root_abs, "db": db, "age_s": st.get("age_s"),
                "indexed_at": st.get("indexed_at")}
    with _FRESH_LOCK:
        st2 = _fresh_state(db, root_abs, interval)
        if st2.get("fresh"):
            return {"ok": True, "refreshed": False, "fresh": True, "reason": "fresh",
                    "root": root_abs, "db": db, "age_s": st2.get("age_s"),
                    "indexed_at": st2.get("indexed_at")}
        db_existed = os.path.exists(db)
        res = index_repo(root_abs, max_files=max_files, db_path=db, embed_url=embed_url)
        if not res.get("ok"):
            out = dict(res)
            out.update({"refreshed": False, "fresh": False, "reason": "error",
                        "root": root_abs})
            return out
        reason = "corrupt" if res.get("quarantined") else (
            "db_missing" if not db_existed else str(st2.get("reason") or "stale"))
        out = dict(res)
        out.update({"refreshed": True, "fresh": True, "reason": reason, "age_s": 0.0,
                    "root": root_abs, "indexed_at": time.time()})
        return out


def _env_on(name):
    return str(os.environ.get(name) or "").strip().lower() in ("1", "true", "yes", "on")


def _watch_interval(value=None):
    raw = value if value is not None else os.environ.get("GAMA_CODEINDEX_WATCH_S", "30")
    try:
        v = float(raw)
    except Exception:
        v = 30.0
    return max(0.05, v)


def _watch_loop(root, db, interval, max_files, stop, key):
    while not stop.is_set():
        err = None
        try:
            ensure_fresh(root, interval, db_path=db, max_files=max_files)
        except Exception as e:
            err = "%s: %s" % (type(e).__name__, str(e)[:160])
        with _WATCH_LOCK:
            ent = _WATCHERS.get(key)
            if ent is not None:
                ent["runs"] = int(ent.get("runs") or 0) + 1
                ent["last_run"] = time.time()
                if err:
                    ent["last_error"] = err
                else:
                    ent["last_error"] = ""
        if stop.wait(interval):
            break
    with _WATCH_LOCK:
        ent = _WATCHERS.get(key)
        if ent is not None and ent.get("thread") is threading.current_thread():
            _WATCHERS.pop(key, None)


def start_watcher(root, interval_s=None, db_path=None, max_files=None, force=False):
    """Start a daemon polling watcher (idempotent per root+db)."""
    global _ATEXIT_REGISTERED
    if not force and not _env_on("GAMA_CODEINDEX_WATCH"):
        return {"ok": True, "enabled": False, "running": False, "started": False}
    if not isinstance(root, str) or not root.strip():
        return {"ok": False, "enabled": True, "running": False, "started": False,
                "err": "path is required"}
    root_abs = _canon_root(root)
    try:
        root_real = os.path.realpath(root_abs)
    except Exception:
        root_real = root_abs
    if root_abs == os.path.abspath(os.sep) or root_real == os.path.abspath(os.sep):
        return {"ok": False, "enabled": True, "running": False, "started": False,
                "err": "refusing filesystem root", "root": root_abs}
    if not os.path.isdir(root_abs):
        return {"ok": False, "enabled": True, "running": False, "started": False,
                "err": "path is not a directory", "root": root_abs}
    try:
        _max_w = max(1, min(32, int(os.environ.get("GAMA_CODEINDEX_WATCH_MAX", "8") or 8)))
    except Exception:
        _max_w = 8
    interval = _watch_interval(interval_s)
    db = os.path.abspath(resolve_db_path(root_abs, db_path))
    key = (root_abs, db)
    with _WATCH_LOCK:
        ent = _WATCHERS.get(key)
        if ent is not None:
            th = ent.get("thread")
            if th is not None and th.is_alive():
                return {"ok": True, "enabled": True, "running": True, "started": False,
                        "root": root_abs, "db": db, "interval_s": ent.get("interval"),
                        "thread": th.name, "thread_id": th.ident}
            _WATCHERS.pop(key, None)
        if key not in _WATCHERS and len(_WATCHERS) >= _max_w:
            return {"ok": False, "enabled": True, "running": False, "started": False,
                    "err": "watcher limit reached", "max": _max_w}
        stop = threading.Event()
        entry = {"root": root_abs, "db": db, "interval": interval, "stop": stop,
                 "runs": 0, "last_run": None, "last_error": "",
                 "started_at": time.time()}
        th = threading.Thread(
            target=_watch_loop,
            args=(root_abs, db, interval, max_files, stop, key),
            daemon=True,
            name="gama-codeindex-watch",
        )
        entry["thread"] = th
        _WATCHERS[key] = entry
        try:
            th.start()
        except Exception as e:
            _WATCHERS.pop(key, None)
            return {"ok": False, "enabled": True, "running": False, "started": False,
                    "err": "%s: %s" % (type(e).__name__, e)}
        if not _ATEXIT_REGISTERED:
            with contextlib.suppress(Exception):
                atexit.register(stop_watcher)
            _ATEXIT_REGISTERED = True
        return {"ok": True, "enabled": True, "running": True, "started": True,
                "root": root_abs, "db": db, "interval_s": interval,
                "thread": th.name, "thread_id": th.ident}


def stop_watcher(root=None, timeout=5.0):
    """Stop matching watcher thread(s) and wait briefly; idempotent."""
    root_abs = _canon_root(root) if root is not None and str(root).strip() else None
    try:
        tmo = max(0.05, float(timeout))
    except Exception:
        tmo = 5.0
    with _WATCH_LOCK:
        keys = [k for k in _WATCHERS if root_abs is None or k[0] == root_abs]
        items = [(_WATCHERS[k].get("stop"), _WATCHERS[k].get("thread"), k) for k in keys]
    for ev, _th, _k in items:
        if ev is not None:
            ev.set()
    stopped = alive = 0
    for ev, th, k in items:
        if th is not None and th is not threading.current_thread():
            th.join(tmo)
            if th.is_alive():
                alive += 1
            else:
                stopped += 1
                with _WATCH_LOCK:
                    ent = _WATCHERS.get(k)
                    if ent is not None and ent.get("thread") is th:
                        _WATCHERS.pop(k, None)
        else:
            stopped += 1
    return {"ok": True, "stopped": stopped, "alive": alive}


def watcher_status(root=None):
    root_abs = _canon_root(root) if root is not None and str(root).strip() else None
    with _WATCH_LOCK:
        rows = []
        for (r, db), ent in _WATCHERS.items():
            if root_abs is not None and r != root_abs:
                continue
            th = ent.get("thread")
            rows.append({"root": r, "db": db, "interval_s": ent.get("interval"),
                         "runs": ent.get("runs"), "last_run": ent.get("last_run"),
                         "last_error": ent.get("last_error") or "",
                         "alive": bool(th is not None and th.is_alive()),
                         "thread": getattr(th, "name", "")})
    return {"ok": True, "enabled": _env_on("GAMA_CODEINDEX_WATCH"),
            "running": bool(rows), "count": len(rows), "threads": rows}


# ---------------------------------------------------------------- search ----
def _lexical_score(query, text):
    ql = query.lower()
    tl = text.lower()
    if ql and ql in tl:
        return 3.0 + 0.5 * tl.count(ql)
    toks = _TOKEN.findall(ql)
    if not toks:
        return 0.0
    words = set(_TOKEN.findall(tl))
    s = 0.0
    for t in toks:
        t = t.lower()
        if t in words:
            s += 1.0
            continue
        fuzzy = False
        for w in words:
            if t in w or w in t:
                fuzzy = True
                break
            n = 0
            for c1, c2 in zip(t, w, strict=False):
                if c1 != c2:
                    break
                n += 1
            if n >= 3:
                fuzzy = True
                break
        if fuzzy:
            s += 0.5
    return s / len(toks)


def _as_patterns(v):
    """Normalizuj include/exclude u listu globova (str -> [str], None -> [])."""
    if v is None:
        return []
    if isinstance(v, str):
        v = [v]
    return [str(p).replace(os.sep, "/").strip() for p in v if str(p).strip()]


def _rel_path(f, root):
    """Relative path of the file with respect to root, always with '/' (glob style)."""
    if root:
        try:
            rel = os.path.relpath(f, root)
        except ValueError:
            rel = f
    else:
        rel = f
    return rel.replace(os.sep, "/")


def _glob_any(rel, patterns):
    return any(fnmatch.fnmatch(rel, p) for p in patterns)


def _connect_readonly(db, timeout=0.15):
    from urllib.parse import quote as _quote
    absdb = os.path.abspath(db)
    uri = "file:%s?mode=ro" % _quote(absdb, safe="/")
    conn = sqlite3.connect(uri, uri=True, timeout=max(0.01, float(timeout)))
    with contextlib.suppress(Exception):
        conn.execute("PRAGMA busy_timeout=%d" % int(max(0.01, float(timeout)) * 1000))
    return conn


def search(path, query, k=10, db_path=None, include=None, exclude=None,
           symbol=None, lexical_only=False, read_only=False, max_rows=0,
           deadline_ms=0):
    """Top-k chunks for the query. If embed misses (or the service is down) ->
    lexical fallback. No hit -> empty list. Corrupted DB -> [].

    Filters (applied BEFORE ranking):
      include/exclude — glob(s) by relative file path (fnmatch),
                        e.g. "*.py", "src/*".
      symbol          — substring match on symbol (case-insensitive).
    When all are None the behavior is identical to the old one (no filters).
    read_only+lexical_only give a no-side-effect, no-network prompt-safe path."""
    inc = _as_patterns(include)
    exc = _as_patterns(exclude)
    sym = (symbol or "").strip().lower() or None
    t0 = time.monotonic()
    deadline_s = max(0.0, float(deadline_ms or 0.0)) / 1000.0
    root = _canon_root(path) if path else None
    _resolved_db = resolve_db_path(root, db_path)
    try:
        if read_only:
            db = _resolved_db
            if not os.path.isfile(db) or os.path.islink(db):
                return []
            try:
                if os.path.getsize(db) < 16 or not _looks_like_sqlite(db):
                    return []
            except OSError:
                return []
            _rwt = min(0.15, deadline_s) if deadline_s > 0 else 0.15
            conn = _connect_readonly(db, timeout=max(0.01, _rwt))
            close_it = conn
        else:
            conn, _ = _connect_ex(_resolved_db)
            close_it = conn
        try:
            if read_only:
                mode = "lexical" if lexical_only else (_forced_mode() or _meta_get(conn, "mode", "lexical"))
            else:
                mode = _forced_mode() or _meta_get(conn, "mode", "lexical")
                if lexical_only:
                    mode = "lexical"
            _cols = "file, line, symbol, text, NULL" if (lexical_only or read_only) else "file, line, symbol, text, vec"
            sql = "SELECT " + _cols + " FROM chunks"
            conds = []
            args = []
            if root:
                pat = (root + os.sep).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                conds.append("file LIKE ? ESCAPE '\\'")
                args.append(pat)
            if sym:
                conds.append("LOWER(COALESCE(symbol, '')) LIKE ?")
                args.append("%" + sym + "%")
            if conds:
                sql += " WHERE " + " AND ".join(conds)
            if max_rows and int(max_rows) > 0:
                sql += " LIMIT ?"
                args.append(int(max_rows))
            rows = conn.execute(sql, tuple(args)).fetchall()
        finally:
            with contextlib.suppress(Exception):
                close_it.close()
        if deadline_s and (time.monotonic() - t0) > deadline_s:
            return []
    except Exception:
        return []
    if root:
        rows = [r for r in rows if r[0].startswith(root + os.sep)]
    if inc or exc:
        kept = []
        for r in rows:
            rel = _rel_path(r[0], root)
            if inc and not _glob_any(rel, inc):
                continue
            if exc and _glob_any(rel, exc):
                continue
            kept.append(r)
        rows = kept
    if not rows or not (query or "").strip():
        return []

    qvec = None
    if mode == "embed" and not lexical_only:
        try:
            qv = _embed([query])
            qvec = qv[0] if qv else None
        except Exception:
            qvec = None

    scored = []
    for f, ln, symb, txt, vecj in rows:
        if deadline_s and (time.monotonic() - t0) > deadline_s:
            break
        lex = _lexical_score(query, txt)
        cos = None
        if qvec and vecj:
            try:
                cos = _cos(qvec, _unpack_vec(vecj))
            except Exception:
                cos = None
        if cos is not None:
            s = 0.7 * max(0.0, cos) + 0.3 * min(1.0, lex / 3.0)
            hit_mode = "hybrid"
        else:
            s = lex
            hit_mode = "lexical"
        if s > 0:
            scored.append((s, f, ln, symb, txt, hit_mode))

    scored.sort(key=lambda x: (-x[0], x[1], x[2]))
    return [
        {
            "file": f,
            "line": ln,
            "symbol": symb,
            "snippet": txt.strip()[:300],
            "score": round(s, 4),
            "mode": hit_mode,
        }
        for s, f, ln, symb, txt, hit_mode in scored[:k]
    ]


# ---------------------------------------------------------- stats / prune ----
def _meta_float(raw, default=0.0):
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def stats(db_path=None, root=None):
    """Index statistics: {ok, chunks, files, db_bytes, mode, indexed_at,
    age_s, missing_on_disk, root[, recovered, quarantined]}. A corrupted DB
    is moved and reported as empty."""
    db = resolve_db_path(root, db_path)
    mode = _forced_mode() or "lexical"
    try:
        if not os.path.exists(db):
            return {
                "ok": True, "chunks": 0, "files": 0, "db_bytes": 0,
                "mode": mode, "indexed_at": 0.0, "age_s": None,
                "missing_on_disk": 0, "root": "",
            }
        conn, quarantined = _connect_ex(db)
        try:
            chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
            files = conn.execute("SELECT COUNT(DISTINCT file) FROM chunks").fetchone()[0]
            mode = _forced_mode() or _meta_get(conn, "mode", "lexical")
            indexed_raw = _meta_get(conn, "indexed_at", None)
            root_raw = _meta_get(conn, "root", "") or ""
            file_rows = [r[0] for r in conn.execute(
                "SELECT DISTINCT file FROM chunks").fetchall()]
        finally:
            conn.close()
        indexed_at = _meta_float(indexed_raw, 0.0)
        if indexed_at < 0:
            indexed_at = 0.0
        if indexed_at:
            age_s = round(max(0.0, time.time() - indexed_at), 2)
        else:
            age_s = None
        missing_on_disk = 0
        for fp in file_rows:
            try:
                if not fp or not os.path.isfile(fp):
                    missing_on_disk += 1
            except Exception:
                missing_on_disk += 1
        out = {
            "ok": True,
            "chunks": chunks,
            "files": files,
            "db_bytes": os.path.getsize(db),
            "mode": mode,
            "indexed_at": indexed_at,
            "age_s": age_s,
            "missing_on_disk": missing_on_disk,
            "root": str(root_raw),
        }
        if quarantined:
            out["recovered"] = True
            out["quarantined"] = quarantined
        return out
    except Exception as e:
        return {"ok": False, "err": f"{type(e).__name__}: {e}"}


def prune(db_path=None, keep_files=0, max_db_mb=200, root=None):
    """Remove chunks of files that no longer exist on disk; VACUUM per limit.

    keep_files: how many most recent MISSING files (by mtime) to keep anyway.
    Deletes ONLY rows in the index — never files on disk.
    Returns {ok, removed_chunks, vacuumed, db_bytes}.
    """
    db = resolve_db_path(root, db_path)
    if not os.path.exists(db):
        return {"ok": True, "removed_chunks": 0, "vacuumed": False, "db_bytes": 0}
    removed = 0
    vacuumed = False
    try:
        conn, _quarantined = _connect_ex(db)
        try:
            rows = conn.execute(
                "SELECT file, MAX(mtime) FROM chunks GROUP BY file"
            ).fetchall()
            mtimes = dict(rows)
            missing = [f for f, _ in rows if not os.path.isfile(f)]
            missing.sort(key=lambda f: mtimes.get(f) or 0.0, reverse=True)
            keep = max(0, int(keep_files or 0))
            for f in missing[keep:]:
                cur = conn.execute("DELETE FROM chunks WHERE file=?", (f,))
                removed += max(0, cur.rowcount)
            conn.commit()
            limit = max(0.0, float(max_db_mb)) * 1024 * 1024
            if os.path.getsize(db) > limit:
                conn.execute("VACUUM")
                vacuumed = True
        finally:
            conn.close()
        return {
            "ok": True,
            "removed_chunks": removed,
            "vacuumed": vacuumed,
            "db_bytes": os.path.getsize(db),
        }
    except Exception as e:
        return {"ok": False, "err": f"{type(e).__name__}: {e}"}


def _emit(obj, as_json):
    text = json.dumps(obj, ensure_ascii=False) if as_json else json.dumps(
        obj, ensure_ascii=False, indent=2
    )
    print(text)


def _cli(argv):
    """CLI: stats|prune|search <q> [--path DIR] [--db DB] [--json].

    Legacy: `gama_codeindex.py <root> [query]` still works (index + search).
    """
    import argparse

    known = {"stats", "prune", "search"}
    if argv and argv[0] not in known and not argv[0].startswith("-"):
        root = argv[0]
        print(json.dumps(index_repo(root), ensure_ascii=False, indent=2))
        if len(argv) > 1:
            print(json.dumps(search(root, argv[1]), ensure_ascii=False, indent=2))
        return 0

    ap = argparse.ArgumentParser(prog="gama_codeindex.py")
    sub = ap.add_subparsers(dest="cmd")

    sp = sub.add_parser("stats", help="statistika indeksa")
    sp.add_argument("--db")
    sp.add_argument("--path")
    sp.add_argument("--json", action="store_true")

    pp = sub.add_parser("prune", help="ocisti nestale fajlove / VACUUM")
    pp.add_argument("--db")
    pp.add_argument("--path")
    pp.add_argument("--keep", type=int, default=0)
    pp.add_argument("--max-mb", type=float, default=200.0)
    pp.add_argument("--json", action="store_true")

    sr = sub.add_parser("search", help="pretraga indeksa")
    sr.add_argument("query")
    sr.add_argument("--path", default=os.getcwd())
    sr.add_argument("--db")
    sr.add_argument("-k", type=int, default=10)
    sr.add_argument("--include", action="append", default=None)
    sr.add_argument("--exclude", action="append", default=None)
    sr.add_argument("--symbol")
    sr.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "stats":
        res = stats(db_path=args.db, root=args.path)
        _emit(res, args.json)
        return 0 if res.get("ok") else 1
    if args.cmd == "prune":
        res = prune(db_path=args.db, keep_files=args.keep, max_db_mb=args.max_mb, root=args.path)
        _emit(res, args.json)
        return 0 if res.get("ok") else 1
    if args.cmd == "search":
        res = search(args.path, args.query, k=args.k, db_path=args.db,
                     include=args.include, exclude=args.exclude,
                     symbol=args.symbol)
        _emit(res, args.json)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    import sys

    sys.exit(_cli(sys.argv[1:]))
