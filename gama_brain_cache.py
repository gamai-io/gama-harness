#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_brain_cache.py -- BRZI PRISTUP BRAINU: L1 LRU + L2 SQLite + L3 semanticki.

Tok za `search(query, scope, k)`:
  1) L1  in-memory LRU (max 500, TTL 60 s)                     -> ~0.01 ms
  2) L2  SQLite /opt/gama-harness/_brain_cache.db (TTL 300 s)  -> ~0.1-0.5 ms
  3) L3  semanticki: embedding upita + cosine >= 0.97 nad
         SQLite tabelom prethodnih upita                       -> ~0.5-3 ms (bez embeda)
  4) MISS pravi poziv brain :8065 /search                      -> 10-80 ms

Kljuc je sha256(normalizovan_upit + scope + k). Normalizacija: lowercase,
dijakritici (c/c/z/s/d), interpunkcija, stop-rijaci i sort rijeci -- zato
"kupci pdv" i "PDV kupci" dijele isti kljuc.

Embed servis (:8064) je OPCIONI i fail-open: ako ne radi, L3 se preskace
bez greske (circuit breaker 30 s da se ne trosi vrijeme na svaki miss).
Samo stdlib (+ opcioni requests). NIKAD ne puca zbog kesa/embed-a.
"""

from __future__ import annotations

import array
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

try:  # opciono; stdlib fallback radi isto
    import requests as _rq
except Exception:  # pragma: no cover
    _rq = None

try:
    import gama_brain_auth as _brain_auth
except Exception:  # pragma: no cover
    try:
        import sys as _sys
        _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import gama_brain_auth as _brain_auth
    except Exception:
        _brain_auth = None

try:  # opciono; bez numpy radi Python fallback (sporije, ali ispravno)
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None

# ------------------------------------------------------------------ config
CACHE_DB = os.environ.get("GAMA_BRAIN_CACHE_DB", "/opt/gama-harness/_brain_cache.db")
BRAIN_URL = os.environ.get("GAMA_BRAIN_URL", "http://127.0.0.1:8065").rstrip("/")
EMBED_URL = os.environ.get("BRAIN_EMBED_URL", "http://127.0.0.1:8064/embed")
EMBED_TIMEOUT = float(os.environ.get("BRAIN_EMBED_TIMEOUT", "3") or 3)
BRAIN_TIMEOUT = float(os.environ.get("GAMA_BRAIN_TIMEOUT", "8") or 8)

L1_MAX = int(os.environ.get("BRAIN_CACHE_L1_MAX", "500") or 500)
L1_TTL = float(os.environ.get("BRAIN_CACHE_L1_TTL", "60") or 60)
L2_TTL = float(os.environ.get("BRAIN_CACHE_L2_TTL", "300") or 300)
SEM_THRESHOLD = float(os.environ.get("BRAIN_SEM_THRESHOLD", "0.97") or 0.97)
SEM_MAX_ROWS = int(os.environ.get("BRAIN_SEM_MAX_ROWS", "2000") or 2000)
EMBED_COOLDOWN = float(os.environ.get("BRAIN_EMBED_COOLDOWN", "15") or 15)
EMB_CACHE_MAX = int(os.environ.get("BRAIN_EMB_CACHE_MAX", "256") or 256)
EMB_CACHE_TTL = float(os.environ.get("BRAIN_EMB_CACHE_TTL", "300") or 300)

# ------------------------------------------------------------------ upit
_FOLD = str.maketrans({
    "č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d",
    "Č": "c", "Ć": "c", "Ž": "z", "Š": "s", "Đ": "d",
})
_PUNCT = re.compile(r"[^0-9a-z\s]+")
_WS = re.compile(r"\s+")

# Bosanski/engleski stop-rijaci (samo one koje ne mijenjaju smisao upita)
STOPWORDS = frozenset("""
a an the of to in on for and or is are was were be been being
koji koja koje kojeg kojem koju kojim koje
sta sto cemu zasto kako kada gdje odakle koliko kolika koliki
je li se su sam si smo ste
i pa te ni niti ili
na u iz od do po za sa bez kod
mi vi on ona ono oni one
da ne
molim please
""".split())


def normalize_query(q) -> str:
    """lowercase -> bez dijakritika -> bez interpunkcije -> bez stop-rijeci -> sort."""
    try:
        s = str(q or "").lower().translate(_FOLD)
        s = _PUNCT.sub(" ", s)
        words = [w for w in _WS.sub(" ", s).split() if w and w not in STOPWORDS]
        if not words:
            words = [w for w in _WS.sub(" ", s).split() if w]
        words.sort()
        return " ".join(words)
    except Exception:  # noqa: BLE001 - fail-open
        return str(q or "").strip().lower()


def cache_key(q, scope="global", k=5) -> str:
    norm = normalize_query(q)
    raw = "%s|%s|%s" % (norm, str(scope or "global"), int(k))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ shared state
_LOCK = threading.RLock()
_L1: "OrderedDict[tuple, tuple]" = OrderedDict()   # key tuple -> (expires, result)
_DB = {"path": None, "conn": None}
_STATS = {"l1_hit": 0, "l2_hit": 0, "sem_hit": 0, "miss": 0, "brain_err": 0}
_EMBED_DOWN_UNTIL = [0.0]
_EMBED_FN = None  # test/dependency injection: fn(text) -> list[float] | None
_EMB_CACHE: "OrderedDict[str, tuple]" = OrderedDict()  # norm -> (expires, vec)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS brain_cache (
    key     TEXT PRIMARY KEY,
    query   TEXT NOT NULL,
    scope   TEXT NOT NULL,
    k       INTEGER NOT NULL,
    value   TEXT NOT NULL,
    created REAL NOT NULL,
    expires REAL NOT NULL,
    hits    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS brain_cache_embed (
    key     TEXT PRIMARY KEY,
    query   TEXT NOT NULL,
    norm    TEXT NOT NULL,
    scope   TEXT NOT NULL,
    k       INTEGER NOT NULL,
    vec     BLOB NOT NULL,
    dim     INTEGER NOT NULL,
    created REAL NOT NULL,
    expires REAL NOT NULL,
    hits    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_brain_embed_scope ON brain_cache_embed(scope, k);
"""


def _now() -> float:
    return time.time()


def _db_path():
    return os.environ.get("GAMA_BRAIN_CACHE_DB") or CACHE_DB


def _connect():
    """Vrati sqlite konekciju (WAL, lazy schema). Fail-open -> None."""
    try:
        path = _db_path()
        with _LOCK:
            conn = _DB.get("conn")
            if conn is not None and _DB.get("path") == path:
                return conn
            if conn is not None:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001, S110
                    pass
                _DB["conn"] = None
            parent = os.path.dirname(path)
            if parent:
                try:
                    os.makedirs(parent, exist_ok=True)
                except Exception:  # noqa: BLE001, S110
                    pass
            conn = sqlite3.connect(path, timeout=5.0, check_same_thread=False)
            for pragma in ("PRAGMA busy_timeout=5000", "PRAGMA journal_mode=WAL",
                           "PRAGMA synchronous=NORMAL"):
                try:
                    conn.execute(pragma)
                except Exception:  # noqa: BLE001, S110
                    pass
            conn.executescript(_SCHEMA)
            conn.commit()
            _DB["path"] = path
            _DB["conn"] = conn
            return conn
    except Exception:  # noqa: BLE001
        return None


def close():
    """Zatvori SQLite konekciju (za testove/restart)."""
    with _LOCK:
        conn = _DB.get("conn")
        _DB["conn"] = None
        _DB["path"] = None
    if conn is not None:
        try:
            conn.close()
        except Exception:  # noqa: BLE001, S110
            pass


def clear(layer="all"):
    """Ocisti L1 i/ili bazu (layer: l1|l2|sem|all)."""
    with _LOCK:
        if layer in ("l1", "all"):
            _L1.clear()
        if layer in ("all", "emb"):
            _EMB_CACHE.clear()
        if layer in ("all", "sem"):
            conn = _connect()
            if conn is not None:
                try:
                    conn.execute("DELETE FROM brain_cache_embed")
                    conn.commit()
                except Exception:  # noqa: BLE001, S110
                    pass
        if layer in ("all", "l2"):
            conn = _connect()
            if conn is not None:
                try:
                    conn.execute("DELETE FROM brain_cache")
                    conn.commit()
                except Exception:  # noqa: BLE001, S110
                    pass


# ------------------------------------------------------------------ L1
def _l1_get(key):
    now = _now()
    with _LOCK:
        item = _L1.get(key)
        if item is None:
            return None
        expires, result = item
        if expires <= now:
            _L1.pop(key, None)
            return None
        _L1.move_to_end(key)
        return result


def _l1_put(key, result):
    with _LOCK:
        _L1[key] = (_now() + L1_TTL, result)
        _L1.move_to_end(key)
        while len(_L1) > L1_MAX:
            _L1.popitem(last=False)


# ------------------------------------------------------------------ L2
def _l2_get(key):
    conn = _connect()
    if conn is None:
        return None
    now = _now()
    try:
        with _LOCK:
            row = conn.execute(
                "SELECT value, expires FROM brain_cache WHERE key=?", (key,)
            ).fetchone()
            if row is None:
                return None
            value, expires = row
            if float(expires) <= now:
                conn.execute("DELETE FROM brain_cache WHERE key=?", (key,))
                conn.commit()
                return None
            conn.execute("UPDATE brain_cache SET hits=hits+1 WHERE key=?", (key,))
            conn.commit()
        return json.loads(value)
    except Exception:  # noqa: BLE001
        return None


def _l2_put(key, query, scope, k, result):
    conn = _connect()
    if conn is None:
        return
    now = _now()
    try:
        with _LOCK:
            conn.execute(
                "INSERT OR REPLACE INTO brain_cache"
                "(key,query,scope,k,value,created,expires,hits) VALUES(?,?,?,?,?,?,?,0)",
                (key, str(query), str(scope or "global"), int(k),
                 json.dumps(result, ensure_ascii=False), now, now + L2_TTL),
            )
            conn.execute("DELETE FROM brain_cache WHERE expires<=?", (now,))
            conn.commit()
    except Exception:  # noqa: BLE001, S110
        pass


# ------------------------------------------------------------------ embed / L3
def _coerce_vec(obj):
    """Prihvati vise formata: {embedding:[]}, OpenAI {data:[{embedding:[]}]}, [[]], []."""
    if obj is None:
        return None
    try:
        if isinstance(obj, dict):
            if "embedding" in obj:
                return _coerce_vec(obj["embedding"])
            data = obj.get("data")
            if isinstance(data, list) and data:
                return _coerce_vec(data[0])
            if isinstance(data, dict) and "embedding" in data:
                return _coerce_vec(data["embedding"])
            for alt in ("embeddings", "vectors", "vec"):
                if alt in obj:
                    return _coerce_vec(obj[alt])
            return None
        if isinstance(obj, (list, tuple)):
            if obj and isinstance(obj[0], (list, tuple)):
                return _coerce_vec(obj[0])
            vec = [float(x) for x in obj]
            return vec if vec else None
    except Exception:  # noqa: BLE001
        return None
    return None


def _emb_cache_get(text):
    key = normalize_query(text) or str(text)
    now = _now()
    with _LOCK:
        item = _EMB_CACHE.get(key)
        if item is None:
            return None
        expires, vec = item
        if expires <= now:
            _EMB_CACHE.pop(key, None)
            return None
        _EMB_CACHE.move_to_end(key)
        return list(vec)


def _emb_cache_put(text, vec):
    key = normalize_query(text) or str(text)
    with _LOCK:
        _EMB_CACHE[key] = (_now() + EMB_CACHE_TTL, list(vec))
        _EMB_CACHE.move_to_end(key)
        while len(_EMB_CACHE) > EMB_CACHE_MAX:
            _EMB_CACHE.popitem(last=False)


def get_embedding(text):
    """Embedding upita; None ako servis nije dostupan. Fail-open + cooldown."""
    cached = _emb_cache_get(text)
    if cached is not None:
        return cached
    if _EMBED_FN is not None:
        try:
            vec = _coerce_vec(_EMBED_FN(text))
            if vec:
                _emb_cache_put(text, vec)
            return vec
        except Exception:  # noqa: BLE001
            return None
    if _now() < _EMBED_DOWN_UNTIL[0]:
        return None
    url = os.environ.get("BRAIN_EMBED_URL") or EMBED_URL
    payload = json.dumps({"input": text, "text": text}).encode("utf-8")
    try:
        if _rq is not None:
            resp = _rq.post(url, data=payload,
                            headers={"Content-Type": "application/json"},
                            timeout=(0.5, EMBED_TIMEOUT))
            if resp.status_code != 200:
                raise RuntimeError("embed http %s" % resp.status_code)
            vec = _coerce_vec(resp.json())
        else:
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=EMBED_TIMEOUT) as r:
                vec = _coerce_vec(json.loads(r.read().decode("utf-8", "replace")))
        if not vec:
            raise RuntimeError("embed empty")
        _EMBED_DOWN_UNTIL[0] = 0.0
        _emb_cache_put(text, vec)
        return vec
    except Exception:  # noqa: BLE001 - fail-open
        _EMBED_DOWN_UNTIL[0] = _now() + EMBED_COOLDOWN
        return None


def _vec_blob(vec):
    return array.array("f", [float(x) for x in vec]).tobytes()


def _blob_vec(blob, dim):
    try:
        if not blob or int(dim) <= 0:
            return None
        arr = array.array("f")
        arr.frombytes(bytes(blob))
        return list(arr) if len(arr) == int(dim) else None
    except Exception:  # noqa: BLE001
        return None


def _cosine(a, b):
    if not a or not b or len(a) != len(b):
        return -1.0
    dot = na = nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return -1.0
    return dot / math.sqrt(na * nb)


def _sem_get(vec, scope, k):
    """Nadji najblizi prethodni upit (cosine >= prag). Vrati (result, score) ili None."""
    conn = _connect()
    if conn is None or not vec:
        return None
    now = _now()
    best = None
    best_score = -1.0
    try:
        with _LOCK:
            rows = conn.execute(
                "SELECT key,vec,dim FROM brain_cache_embed "
                "WHERE scope=? AND k=? AND expires>? ORDER BY created DESC LIMIT ?",
                (str(scope or "global"), int(k), now, SEM_MAX_ROWS),
            ).fetchall()
        dim = len(vec)
        usable = [(key, blob) for key, blob, d in rows if int(d) == dim and blob]
        if not usable:
            return None
        if _np is not None:
            mat = _np.frombuffer(b"".join(blob for _, blob in usable),
                                 dtype=_np.float32).reshape(len(usable), dim)
            qv = _np.asarray(vec, dtype=_np.float32)
            qn = float(_np.linalg.norm(qv))
            if qn > 0.0:
                norms = _np.linalg.norm(mat, axis=1)
                sims = (mat @ qv) / _np.maximum(norms * qn, 1e-12)
                idx = int(sims.argmax())
                best_score = float(sims[idx])
                best = usable[idx][0]
        else:
            for key, blob in usable:
                score = _cosine(vec, _blob_vec(blob, dim))
                if score > best_score:
                    best_score, best = score, key
        if best is None or best_score < SEM_THRESHOLD:
            return None
        row = conn.execute(
            "SELECT value,expires FROM brain_cache WHERE key=?", (best,)
        ).fetchone()
        if row is None or float(row[1]) <= now:
            return None
        with _LOCK:
            conn.execute("UPDATE brain_cache SET hits=hits+1 WHERE key=?", (best,))
            conn.execute("UPDATE brain_cache_embed SET hits=hits+1 WHERE key=?", (best,))
            conn.commit()
        return json.loads(row[0]), best_score
    except Exception:  # noqa: BLE001
        return None


def _sem_put(key, query, scope, k, vec):
    conn = _connect()
    if conn is None or not vec:
        return
    now = _now()
    try:
        with _LOCK:
            conn.execute(
                "INSERT OR REPLACE INTO brain_cache_embed"
                "(key,query,norm,scope,k,vec,dim,created,expires,hits) "
                "VALUES(?,?,?,?,?,?,?,?,?,0)",
                (key, str(query), normalize_query(query), str(scope or "global"), int(k),
                 _vec_blob(vec), len(vec), now, now + L2_TTL),
            )
            conn.execute("DELETE FROM brain_cache_embed WHERE expires<=?", (now,))
            conn.commit()
    except Exception:  # noqa: BLE001, S110
        pass


# ------------------------------------------------------------------ brain
def _fetch_brain(query, scope, k):
    """Pravi poziv brain :8065 /search. Vrati dict sa hits ili fail-open dict."""
    params = {"q": str(query), "k": int(k)}
    if scope:
        params["scope"] = str(scope)
    url = "%s/search?%s" % (BRAIN_URL, urllib.parse.urlencode(params))
    hdrs = _brain_auth.brain_headers() if _brain_auth is not None else {}
    try:
        if _rq is not None:
            resp = _rq.get(url, timeout=BRAIN_TIMEOUT, headers=hdrs)
            resp.raise_for_status()
            data = resp.json()
        else:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=BRAIN_TIMEOUT) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
        if isinstance(data, dict) and isinstance(data.get("hits"), list):
            return data
        if isinstance(data, list):
            return {"ok": True, "hits": data, "count": len(data)}
        return {"ok": False, "hits": [], "count": 0, "error": "bad brain response"}
    except Exception as exc:  # noqa: BLE001 - fail-open
        _STATS["brain_err"] += 1
        return {"ok": False, "hits": [], "count": 0,
                "error": "%s: %s" % (type(exc).__name__, exc)}


# ------------------------------------------------------------------ API
def search(query, scope="global", k=5, skip_exact=False, use_semantic=True):
    """Kesirani brain search.

    Vrati dict kao brain (`hits`, `count`, `q`, `scope`) + `_cache` metapodatke:
    {layer: l1|l2|semantic|miss, ms: float, key: sha256, score: float|None}.
    `skip_exact` preskace L2 exact-key lookup (za mjerenje semantickog sloja);
    tada se popunjava i exact L2 zapis ako je pronaden semanticki pogodak.
    """
    t0 = time.perf_counter()
    key = cache_key(query, scope, k)
    l1_key = (key, str(scope or "global"), int(k))
    norm = normalize_query(query)

    def _finish(result, layer, score=None):
        ms = (time.perf_counter() - t0) * 1000.0
        out = dict(result) if isinstance(result, dict) else {"hits": result}
        out.setdefault("q", str(query))
        out.setdefault("scope", str(scope or "global"))
        out.setdefault("count", len(out.get("hits") or []))
        out["_cache"] = {"layer": layer, "ms": round(ms, 3),
                         "key": key, "norm": norm, "score": score}
        return out

    # 1) L1
    hit = _l1_get(l1_key)
    if hit is not None:
        _STATS["l1_hit"] += 1
        return _finish(hit, "l1")

    # 2) L2 exact
    if not skip_exact:
        hit = _l2_get(key)
        if hit is not None:
            _STATS["l2_hit"] += 1
            _l1_put(l1_key, hit)
            return _finish(hit, "l2")

    # 3) L3 semanticki
    vec = None
    if use_semantic:
        vec = get_embedding(norm or str(query))
        if vec:
            found = _sem_get(vec, scope, k)
            if found is not None:
                result, score = found
                _STATS["sem_hit"] += 1
                _l1_put(l1_key, result)
                _l2_put(key, query, scope, k, result)
                return _finish(result, "semantic", score)

    # 4) MISS -> brain
    _STATS["miss"] += 1
    result = _fetch_brain(query, scope, k)
    if result.get("ok", True) or result.get("hits"):
        _l1_put(l1_key, result)
        _l2_put(key, query, scope, k, result)
        if vec:
            _sem_put(key, query, scope, k, vec)
    return _finish(result, "miss")


cached_search = search


def stats():
    """Brojaci pogodaka + velicina L1 i tabela."""
    with _LOCK:
        l1_size = len(_L1)
        l2_rows = sem_rows = 0
        conn = _connect()
        if conn is not None:
            try:
                l2_rows = conn.execute("SELECT COUNT(*) FROM brain_cache").fetchone()[0]
                sem_rows = conn.execute(
                    "SELECT COUNT(*) FROM brain_cache_embed").fetchone()[0]
            except Exception:  # noqa: BLE001, S110
                pass
    total = sum(_STATS.values()) - _STATS["brain_err"]
    return {
        "counters": dict(_STATS),
        "hit_rate": (total - _STATS["miss"]) / total if total > 0 else 0.0,
        "l1_size": l1_size,
        "emb_cache_size": len(_EMB_CACHE),
        "l1_max": L1_MAX,
        "l2_rows": l2_rows,
        "sem_rows": sem_rows,
        "ttl": {"l1": L1_TTL, "l2": L2_TTL},
        "embed_down": _now() < _EMBED_DOWN_UNTIL[0],
        "db": _db_path(),
    }


def _cli(argv):
    import argparse

    ap = argparse.ArgumentParser(description="Kesirani brain search (L1/L2/semantic)")
    ap.add_argument("query", nargs="+")
    ap.add_argument("--scope", default="global")
    ap.add_argument("-k", type=int, default=5)
    ap.add_argument("--no-semantic", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args(argv)
    if args.stats:
        print(json.dumps(stats(), ensure_ascii=False, indent=2))
        return 0
    q = " ".join(args.query)
    res = search(q, scope=args.scope, k=args.k,
                 use_semantic=not args.no_semantic)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    print("cache=%s %.3f ms hits=%d" % (
        res["_cache"]["layer"], res["_cache"]["ms"], res.get("count", 0)))
    for h in (res.get("hits") or [])[:args.k]:
        print("- [%s] %s" % (h.get("kind") or h.get("source") or "?",
                             str(h.get("text") or "")[:160].replace("\n", " ")))
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
