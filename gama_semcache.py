#!/usr/bin/env python3
# GAMA_SEMCACHE_V1 (2026-10-15): semanticki kes odgovora (embedding + kosinus).
# Svrsishodno za: skupe LLM odgovore na PONOVLJENE/priblizne upite -> vrati kes (bez LLM).
# NE kesira svjeze/akcione (guard u pozivaocu, kao i exact answer cache).
import os, re, sqlite3, json, math, hashlib, time, urllib.request

DB = os.environ.get("GAMA_SEMCACHE_DB", "/opt/gama-harness/_semcache.db")
EMB_URL = os.environ.get("GAMA_EMB_URL", "http://127.0.0.1:8064/v1/embeddings")
EMB_MODEL = os.environ.get("GAMA_EMB_MODEL", "bge-m3")
THR = float(os.environ.get("GAMA_SEMCACHE_THR", "0.93"))     # kosinus prag za HIT
# ANTONIM_GUARD_V1: upiti koji mijenjaju smisao ne smiju se keširati kao isti
_NEG_SIG = ("ne ", "nemoj", "isklju", "uklju", "obri", "izbri", "stop", "prekini",
            "ponisti", "vrati", "ukini", "zabrani", "dozvoli")
# ANTONIM_GUARD_WORD_V1: rijec-boundary (npr. "stopa" NIJE negacija "stop").
_ANS_NEG_RE = re.compile(
    r"(?<!\w)(?:nemoj|isklju\w*|uklju\w*|obri[sš]\w*|izbri[sš]\w*|prekini|"
    r"poni[sš]ti|ukini|zabrani)(?!\w)", re.I)
_NEG_RE = re.compile(
    r"(?<!\w)(?:ne|nemoj|isklju\w*|uklju\w*|obri[sš]\w*|izbri[sš]\w*|stop|prekini|"
    r"poni[sš]ti|vrati|ukini|zabrani|dozvoli)(?!\w)", re.I)
TTL = int(os.environ.get("GAMA_SEMCACHE_TTL", "3600"))      # CORE_B: 1h (bilo 6h)
MAX = int(os.environ.get("GAMA_SEMCACHE_MAX", "3000"))


_E_CACHE = {}


def _embed(text):
    _k = str(text or "")[:600]
    if _k in _E_CACHE:
        return _E_CACHE[_k]
    try:
        body = json.dumps({"model": EMB_MODEL, "input": [text]}).encode()
        r = urllib.request.Request(EMB_URL, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=8) as x:
            _v = json.loads(x.read().decode())["data"][0]["embedding"]
            if _v:
                if len(_E_CACHE) > 512:
                    _E_CACHE.clear()
                _E_CACHE[_k] = _v
            return _v
    except Exception:
        try:  # fallback na harness embed radnika
            import gama_embed_worker as E
            v = E.embed([text])
            return v[0] if v else None
        except Exception:
            return None


def _cos(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    s = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return s / (na * nb) if na and nb else 0.0


STATS = os.environ.get("GAMA_SEMCACHE_STATS", os.path.join(os.path.dirname(DB) or ".", "_semcache_stats.json"))


def _stats_inc(**kw):
    """SEMCACHE_STATS_V1: atomski brojaci hits/misses/puts/errors (za cache_stats alat)."""
    try:
        import fcntl
        lockp = STATS + ".lock"
        with open(lockp, "a+") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                with open(STATS, encoding="utf-8") as f:
                    d = json.load(f)
            except Exception:
                d = {}
            for k, v in kw.items():
                d[k] = int(d.get(k, 0)) + int(v)
            d["updated"] = int(time.time())
            tmp = STATS + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, STATS)
    except Exception:
        pass


def _db():
    c = sqlite3.connect(DB, timeout=5)
    c.execute("CREATE TABLE IF NOT EXISTS sc(h TEXT PRIMARY KEY,q TEXT,emb TEXT,a TEXT,ts REAL,sid TEXT)")  # SID_KEY_V1
    try:
        c.execute("ALTER TABLE sc ADD COLUMN sid TEXT")
    except Exception:
        pass
    return c


def put(q, a, sid=None):
    e = _embed(q)
    if not e or not a:
        _stats_inc(put_skip=1)
        return False
    h = hashlib.md5(((str(sid) + "|") if sid else "") .encode() + q.encode()).hexdigest()
    c = _db()
    c.execute("INSERT OR REPLACE INTO sc(h,q,emb,a,ts,sid) VALUES(?,?,?,?,?,?)", (h, q, json.dumps(e), a, time.time(), sid))
    try:
        c.execute("DELETE FROM sc WHERE ts < ?", (time.time() - TTL,))
        n = c.execute("SELECT COUNT(*) FROM sc").fetchone()[0]
        if n > MAX:
            c.execute("DELETE FROM sc WHERE h IN (SELECT h FROM sc ORDER BY ts ASC LIMIT ?)", (n - MAX,))
    except Exception:
        pass
    c.commit(); c.close()
    _stats_inc(puts=1)
    return True


def get(q, sid=None):
    # SEMCACHE_EMPTY_FAST_V1: prazna baza -> ne trosi embedding poziv.
    try:
        c0 = _db()
        n0 = c0.execute("SELECT COUNT(*) FROM sc").fetchone()[0]
        c0.close()
        if not n0:
            _stats_inc(misses=1, empty=1)
            return None
    except Exception:
        pass
    e = _embed(q)
    if not e:
        _stats_inc(misses=1, embed_err=1)
        return None
    c = _db(); now = time.time(); best = 0.0; besta = None
    _qn = tuple(sorted(re.findall(r"\d+", str(q))))  # NUM_EXACT_V1: "promet 2019" != "promet 2026"
    for h, qq, emb, a, ts, rsid in c.execute("SELECT h,q,emb,a,ts,sid FROM sc"):
        if now - ts > TTL:
            continue
        if _qn != tuple(sorted(re.findall(r"\d+", str(qq)))):
            continue
        # SID_SCOPE_V1: tudji sid se nikad ne servira; bez sid-a samo globalni zapisi
        if sid is None:
            if rsid:
                continue
        elif rsid not in (None, sid):
            continue
        sc = _cos(e, json.loads(emb))
        if sc > best:
            best = sc; besta = a
    c.close()
    try:
        if _NEG_RE.search(str(q or "")):
            _stats_inc(misses=1, neg_guard=1)
            return None          # akcioni/negirajući upit — nikad semantički HIT
        # ANSWER_NEG_GUARD_OFF_V1 (2026-11-18): odgovori cesto sadrze termine
        # ("ponisti transakciju", "stop svijet") — guard na odgovor je davao false-positive.
        # Query-side guard + numeric guard + sid scope su dovoljni.
    except Exception:
        pass
    if besta is not None and best >= THR:
        _stats_inc(hits=1)
        return besta
    _stats_inc(misses=1)
    return None


def clear():
    c = _db(); c.execute("DELETE FROM sc"); c.commit(); c.close()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "clear":
        clear(); print("cleared"); sys.exit(0)
    print("semcache ok, thr=%.2f ttl=%ds db=%s" % (THR, TTL, DB))
