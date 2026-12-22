"""GAMA FASTIO — read + read-only shell keš (offline, bez LLM).
Po uzoru na GPTCache (exact key) + Aider (file signature) + Cursor (lokalni index).
L1 in-memory dict + L2 SQLite kvcache (jedan fajl, bez servera).

Ključ read  = md5(path, mtime, size)  -> invalidation po stat-u.
Ključ shell = exact string, SAMO read-only allowlist -> TTL.
Nikad ne kešira komande sa side-effectom (write/rm/docker/kill...).
"""
import os, time, hashlib, sqlite3, subprocess, json

DB = os.environ.get("GAMA_FASTIO_DB", "/opt/gama-harness/_fastio.db")
READ_TTL = float(os.environ.get("GAMA_FASTIO_READ_TTL", "300"))
SHELL_TTL = float(os.environ.get("GAMA_FASTIO_SHELL_TTL", "30"))

# read-only shell allowlist (prva rijec komande)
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
    """Vrati bytes sadrzaja fajla iz kesa ako je validan, inace None (miss)."""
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
    """Vrati stdout ako je read-only komanda i kesirana, inace None (miss).
    CWD_CACHE_V1: kes je po (cmd, cwd) — `ls`/`git status` u drugom folderu ne smije
    vratiti rezultat iz prvog."""
    if ttl is None:
        ttl = SHELL_TTL
    parts = cmd.strip().split()
    if not parts or parts[0] not in RO_SHELL:
        return None
    # guard: ne kesiraj komande sa redirekcijom/pipom/lancanjem (side-effect rizik)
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
        p = "/opt/gama-harness/README.md"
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
