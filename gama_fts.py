"""GAMA FTS — instant full-text search of read files (offline).
Uses Python sqlite3 directly when FTS5 is available; otherwise falls back to
the sqlite3 CLI (which may have FTS5 even if Python's sqlite3 does not).

index_file / index_dir -> FTS5 table (path, line, content).
search(q) -> [{path, line, snippet}] by rank, ~1ms (full=True -> content).
"""
import os, re, sqlite3, subprocess, sys, threading, time, json

DB = os.path.expanduser(os.environ.get("GAMA_FTS_DB", "~/.gamacode/_fts.db"))
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "backup", "arhiva"}

_NATIVE_FTS5 = None
_CONNS = {}
_CONN_LOCK = threading.RLock()
_MAX_CONNS = max(1, int(os.environ.get("GAMA_FTS_MAX_CONNS", "8") or 8))


def _native_available():
    """Probe Python sqlite3 for FTS5 once (safe in-memory probe)."""
    global _NATIVE_FTS5
    if _NATIVE_FTS5 is None:
        try:
            c = sqlite3.connect(":memory:")
            try:
                c.execute("CREATE VIRTUAL TABLE _gama_fts_probe USING fts5(x)")
                _NATIVE_FTS5 = True
            except Exception:
                _NATIVE_FTS5 = False
            finally:
                try:
                    c.close()
                except Exception:
                    pass
        except Exception:
            _NATIVE_FTS5 = False
    return bool(_NATIVE_FTS5)


def _db_path():
    return os.path.abspath(os.path.expanduser(str(DB)))


def _conn_key():
    return (_db_path(), threading.get_ident())


def _get_conn():
    """Thread-local-ish cached connection keyed by (db path, thread id)."""
    key = _conn_key()
    with _CONN_LOCK:
        conn = _CONNS.pop(key, None) if key in _CONNS else None
        if conn is not None:
            _CONNS[key] = conn  # refresh LRU position
            return conn
        path = key[0]
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        while len(_CONNS) >= _MAX_CONNS:
            old_key = next(iter(_CONNS))
            old_conn = _CONNS.pop(old_key, None)
            if old_conn is not None:
                try:
                    old_conn.close()
                except Exception:
                    pass
        conn = sqlite3.connect(path, timeout=30)
        try:
            conn.execute("PRAGMA busy_timeout=30000")
        except Exception:
            pass
        _CONNS[key] = conn
        return conn


def _drop_conn():
    key = _conn_key()
    with _CONN_LOCK:
        conn = _CONNS.pop(key, None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass


def close_conns():
    """Close and clear all cached native sqlite3 connections."""
    with _CONN_LOCK:
        items = list(_CONNS.values())
        _CONNS.clear()
    for conn in items:
        try:
            conn.close()
        except Exception:
            pass


def _native_init(conn):
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS files USING fts5(path, line, content)")
    conn.commit()


def _run(sql):
    try:
        p = subprocess.run(["sqlite3", DB], input=sql, capture_output=True, text=True, timeout=60)
        return p.stdout
    except Exception:
        return ""


def _run_json(sql):
    try:
        p = subprocess.run(["sqlite3", "-json", DB], input=sql, capture_output=True, text=True, timeout=60)
        return p.stdout
    except Exception:
        return ""


def init():
    if _native_available():
        try:
            conn = _get_conn()
            _native_init(conn)
            return
        except Exception:
            _drop_conn()
    _run("CREATE VIRTUAL TABLE IF NOT EXISTS files USING fts5(path, line, content);")


def _esc(s):
    return str(s).replace("'", "''")


def _fts_query(q):
    """Build a safe FTS5 MATCH expression (quoted tokens, implicit AND).
    Prevents FTS syntax errors / injection from raw user query."""
    toks = re.findall(r"\w+", str(q or ""), re.UNICODE)
    if not toks:
        return None
    return " ".join('"' + t.replace('"', '""') + '"' for t in toks)


def index_file(path, clear_first=False):
    try:
        with open(path, "r", errors="replace") as f:
            lines = f.read().splitlines()
    except Exception:
        return 0
    spath = str(path)
    rows = [(spath, str(i), ln) for i, ln in enumerate(lines, 1)]
    if _native_available():
        try:
            conn = _get_conn()
            _native_init(conn)
            with conn:
                conn.execute("DELETE FROM files WHERE path=?", (spath,))
                if rows:
                    conn.executemany(
                        "INSERT INTO files(path, line, content) VALUES(?, ?, ?)",
                        rows,
                    )
            return len(rows)
        except Exception:
            _drop_conn()
            global _NATIVE_FTS5
            _NATIVE_FTS5 = False
    init()
    # Fallback: sqlite3 CLI path (kept for environments without native FTS5).
    _run("DELETE FROM files WHERE path='%s';" % _esc(spath))
    cnt = 0
    for i in range(0, len(rows), 500):
        chunk = rows[i:i + 500]
        vals = ",".join("('%s','%s','%s')" % (_esc(p), _esc(ln), _esc(ct)) for p, ln, ct in chunk)
        _run("INSERT INTO files(path,line,content) VALUES %s;" % vals)
        cnt += len(chunk)
    return cnt


def index_dir(root, exts=None):
    init()
    total = 0
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for fn in files:
            if exts and not any(fn.endswith(e) for e in exts):
                continue
            p = os.path.join(dirpath, fn)
            total += index_file(p)
    return total


def _search_cli(query, limit, full):
    init()
    qq = _esc(query)
    if full:
        out = _run_json(
            "SELECT path, line, content FROM files WHERE files MATCH '%s' ORDER BY rank LIMIT %d;" % (qq, limit)
        )
        try:
            return json.loads(out) if out.strip() else []
        except Exception:
            return []
    out = _run(
        "SELECT path, line, snippet(files, 2, '[', ']', '...', 10) "
        "FROM files WHERE files MATCH '%s' ORDER BY rank LIMIT %d;" % (qq, limit)
    )
    res = []
    for l in out.strip().split("\n"):
        if not l.strip():
            continue
        parts = l.split("|", 2)
        res.append({"path": parts[0], "line": parts[1], "snippet": parts[2] if len(parts) > 2 else ""})
    return res


def search(q, limit=25, full=False):
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 25
    if limit <= 0:
        return []
    query = _fts_query(q)
    if not query:
        return []
    if _native_available():
        global _NATIVE_FTS5
        conn = None
        try:
            conn = _get_conn()
            _native_init(conn)
            if full:
                rows = conn.execute(
                    "SELECT path, line, content FROM files WHERE files MATCH ? ORDER BY rank LIMIT ?",
                    (query, limit),
                ).fetchall()
                return [{"path": r[0], "line": r[1], "content": r[2]} for r in rows]
            rows = conn.execute(
                "SELECT path, line, snippet(files, 2, '[', ']', '...', 10) "
                "FROM files WHERE files MATCH ? ORDER BY rank LIMIT ?",
                (query, limit),
            ).fetchall()
            return [
                {"path": r[0], "line": r[1], "snippet": r[2] if r[2] is not None else ""}
                for r in rows
            ]
        except sqlite3.OperationalError:
            if conn is None:
                # Connection itself failed -> disable native path and use CLI.
                _drop_conn()
                _NATIVE_FTS5 = False
            else:
                return []
        except Exception:
            _drop_conn()
            _NATIVE_FTS5 = False
    return _search_cli(query, limit, full)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "bench":
        target = "~/.gamacode/gama_harness.py"
        t0 = time.time()
        n = index_file(target)
        idx_ms = (time.time() - t0) * 1000
        t0 = time.time()
        hits = search("TOOL_CACHE_V1")
        q_ms = (time.time() - t0) * 1000
        print(json.dumps({
            "indexed_lines": n,
            "index_ms": round(idx_ms, 1),
            "query_ms": round(q_ms, 2),
            "hits": len(hits),
            "top": hits[0] if hits else None,
        }, ensure_ascii=False))
    elif len(sys.argv) >= 3 and sys.argv[1] == "search":
        print(json.dumps(search(sys.argv[2]), ensure_ascii=False))
    elif len(sys.argv) >= 3 and sys.argv[1] == "index":
        p = sys.argv[2]
        t0 = time.time()
        n = index_dir(p) if os.path.isdir(p) else index_file(p)
        print(json.dumps({"indexed": n, "ms": round((time.time() - t0) * 1000, 1)}))
    else:
        print("upotreba: gama_fts.py bench | search <q> | index <path>")
