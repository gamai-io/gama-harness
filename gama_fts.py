"""GAMA FTS — instant full-text search of read files (offline).
Python sqlite3 on localnode lacks FTS5, so it goes through the sqlite3 CLI (which has it).

index_file / index_dir -> FTS5 table (path, line, content).
search(q) -> [(path, line, snippet)] by rank, ~1ms.
"""
import os, subprocess, time, json

DB = os.path.expanduser(os.environ.get("GAMA_FTS_DB", "~/.gamacode/_fts.db"))
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "backup", "arhiva"}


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
    _run("CREATE VIRTUAL TABLE IF NOT EXISTS files USING fts5(path, line, content);")


def _esc(s):
    return str(s).replace("'", "''")


def index_file(path, clear_first=False):
    try:
        with open(path, "r", errors="replace") as f:
            lines = f.read().splitlines()
    except Exception:
        return 0
    init()
    if clear_first:
        _run("DELETE FROM files WHERE path='%s';" % _esc(path))
    else:
        _run("DELETE FROM files WHERE path='%s';" % _esc(path))  # idempotent: refresh
    rows = []
    for i, ln in enumerate(lines, 1):
        rows.append("('%s','%d','%s')" % (_esc(path), i, _esc(ln)))
    cnt = 0
    for i in range(0, len(rows), 500):
        _run("INSERT INTO files(path,line,content) VALUES %s;" % ",".join(rows[i:i + 500]))
        cnt += len(rows[i:i + 500])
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


def search(q, limit=25, full=False):
    init()
    qq = _esc(q)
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


if __name__ == "__main__":
    import sys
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
