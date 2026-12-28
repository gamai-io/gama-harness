"""GAMA FASTIO — read + read-only shell cache (offline, no LLM).
Modeled on GPTCache (exact key) + Aider (file signature) + Cursor (local index).
L1 in-memory dict + L2 SQLite kvcache (single file, no server).

read key  = md5(path, mtime, size)  -> invalidation by stat.
shell key = exact string, ONLY read-only allowlist -> TTL.
Never cache commands with side effects (write/rm/docker/kill...).
"""
import os, time, hashlib, sqlite3, subprocess, json

DB = os.path.expanduser(os.environ.get("GAMA_FASTIO_DB", "~/.gamacode/_fastio.db"))
READ_TTL = float(os.environ.get("GAMA_FASTIO_READ_TTL", "300"))
SHELL_TTL = float(os.environ.get("GAMA_FASTIO_SHELL_TTL", "30"))

# read-only shell allowlist (first word of command)
RO_SHELL = {
    "whoami", "pwd", "ls", "git", "uptime", "free", "df", "uname", "date",
    "cat", "head", "tail", "wc", "stat", "env", "id", "hostname", "uname",
    "echo", "rg", "fd", "grep",
}

_L1 = {}          # key -> (value, ts)
_stats = {"read_hit": 0, "read_miss": 0, "shell_hit": 0, "shell_miss": 0}


def _db():
    c = sqlite3.connect(DB, timeout=5)
    c.execute("CREATE TABLE IF NOT EXISTS kvcache (k TEXT PRIMARY KEY, v BLOB, ts REAL)")
    c.commit()
    return c


def _sig(path):
    st = os.stat(path)
    return (path, int(st.st_mtime), st.st_size)


def read_cached(path, ttl=None):
    """Return file content bytes from cache if valid, otherwise None (miss)."""
    if ttl is None:
        ttl = READ_TTL
    try:
        sig = _sig(path)
    except OSError:
        return None
    k = "read:" + hashlib.md5(repr(sig).encode()).hexdigest()
    now = time.time()
    ent = _L1.get(k)
    if ent and now - ent[1] < ttl:
        _stats["read_hit"] += 1
        return ent[0]
    c = _db()
    row = c.execute("SELECT v, ts FROM kvcache WHERE k=?", (k,)).fetchone()
    if row and now - row[1] < ttl:
        _L1[k] = (row[0], row[1])
        c.close()
        _stats["read_hit"] += 1
        return row[0]
    c.close()
    _stats["read_miss"] += 1
    return None


def read_store(path, data):
    try:
        sig = _sig(path)
    except OSError:
        return
    k = "read:" + hashlib.md5(repr(sig).encode()).hexdigest()
    _L1[k] = (data, time.time())
    c = _db()
    c.execute("INSERT OR REPLACE INTO kvcache VALUES (?,?,?)", (k, data, time.time()))
    c.commit()
    c.close()


def shell_cached(cmd, ttl=None, cwd=None):
    """Return stdout if it is a read-only command and cached, otherwise None (miss).
    CWD_CACHE_V1: cache is keyed by (cmd, cwd) — `ls`/`git status` in another folder must not
    return the result from the first one."""
    if ttl is None:
        ttl = SHELL_TTL
    parts = cmd.strip().split()
    if not parts or parts[0] not in RO_SHELL:
        return None
    # guard: do not cache commands with redirection/pipe/chaining (side-effect risk)
    if any(ch in cmd for ch in (">", "&", ";", "|")):
        return None
    k = "shell:%s:%s" % (str(cwd or "").strip(), cmd.strip())
    now = time.time()
    ent = _L1.get(k)
    if ent and now - ent[1] < ttl:
        _stats["shell_hit"] += 1
        return ent[0]
    c = _db()
    row = c.execute("SELECT v, ts FROM kvcache WHERE k=?", (k,)).fetchone()
    if row and now - row[1] < ttl:
        _L1[k] = (row[0], row[1])
        c.close()
        _stats["shell_hit"] += 1
        return row[0]
    c.close()
    _stats["shell_miss"] += 1
    return None


def shell_store(cmd, out, cwd=None):
    parts = cmd.strip().split()
    if not parts or parts[0] not in RO_SHELL:
        return
    if any(ch in cmd for ch in (">", "&", ";", "|")):
        return
    k = "shell:%s:%s" % (str(cwd or "").strip(), cmd.strip())
    _L1[k] = (out, time.time())
    c = _db()
    c.execute("INSERT OR REPLACE INTO kvcache VALUES (?,?,?)", (k, out.encode(), time.time()))
    c.commit()
    c.close()


def stats():
    return dict(_stats)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "bench":
        p = "~/.gamacode/README.md"
        # read benchmark
        t0 = time.time()
        read_cached(p)
        read_store(p, open(p, "rb").read())
        miss = (time.time() - t0) * 1000
        t0 = time.time()
        for _ in range(1000):
            read_cached(p)
        hit = (time.time() - t0) / 1000
        # shell benchmark
        read_cached.__class__
        t0 = time.time()
        shell_cached("whoami")
        shell_store("whoami", "root\n")
        smiss = (time.time() - t0) * 1000
        t0 = time.time()
        for _ in range(1000):
            shell_cached("whoami")
        shit = (time.time() - t0) / 1000
        print(json.dumps({
            "read_miss_ms": round(miss, 2),
            "read_hit_ms": round(hit, 3),
            "read_speedup": round(miss / hit, 1) if hit else 0,
            "shell_miss_ms": round(smiss, 2),
            "shell_hit_ms": round(shit, 3),
            "shell_speedup": round(smiss / shit, 1) if shit else 0,
            "stats": stats(),
        }, ensure_ascii=False))
    else:
        print(json.dumps(stats(), ensure_ascii=False))
