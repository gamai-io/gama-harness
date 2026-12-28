# -*- coding: utf-8 -*-
"""GAMA gated semantic cache (4 gates).

The naive semantic cache returns a stale/wrong answer (51-60% of raw hits are
unusable, only 1.1-2.2% useful). This module therefore does NOT return a hit until
all four gates pass:

  Gate 1  normalization + exact hash      -> if it matches, return immediately
  Gate 2  embedding cosine >= threshold AND same intent class (gama_intent)
  Gate 3  numbers / IDs / codes / dates   -> must be identical
  Gate 4  freshness: TTL + no stale flag + brain status is not stale/wrong

API:
    c = GatedSemCache()
    c.put(query, response, meta, ttl)   -> {"ok": bool, "id": int|None, "reason": str}
    c.get(query)                        -> (response|None, {"gate","sim","latency_ms",...})
    c.stats()

Embedding: OpenAI-compatible :8064/v1/embeddings (bge-m3). If embed is not
available, operation is fail-open: only Gate 1 (exact) works, semantic hits are
NOT served. SQLite: ~/.gamacode/_semcache.db (GAMA_SEMCACHE_DB).

Safety heuristic: a query containing numbers must NOT be cached if
the response does not repeat those numbers (numeric query + response without a number = risk
of serving an answer for a different number).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.request
from decimal import Decimal, InvalidOperation

try:  # numpy is standard in the harness; fallback is pure Python
    import numpy as _np
except Exception:  # pragma: no cover
    _np = None

DB_PATH = os.path.expanduser(os.environ.get("GAMA_SEMCACHE_DB", "~/.gamacode/_semcache.db"))
EMBED_URL = os.environ.get("GAMA_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")
EMBED_MODEL = os.environ.get("GAMA_EMBED_MODEL", "bge-m3")
DEFAULT_THRESHOLD = float(os.environ.get("GAMA_SEMCACHE_THRESHOLD", "0.97"))
DEFAULT_TTL = float(os.environ.get("GAMA_SEMCACHE_TTL", "900"))
DEFAULT_CANDIDATES = int(os.environ.get("GAMA_SEMCACHE_CANDIDATES", "5000"))
EMBED_TIMEOUT = float(os.environ.get("GAMA_SEMCACHE_EMBED_TIMEOUT", "1.5"))

_TRANSLIT = str.maketrans({
    "č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "d",
    "Č": "c", "Ć": "c", "Š": "s", "Ž": "z", "Đ": "d",
})
_WS = re.compile(r"\s+")
_TRAIL = re.compile(r"[\s?!.;,]+$")
_DIGIT_TOKEN = re.compile(r"[a-z0-9][a-z0-9._/\-]*\d[a-z0-9._/\-]*|\d[a-z0-9._/\-]*")
_PURE_NUM = re.compile(r"^\d+(?:[.,]\d+)*$")
_DATE_TOK = re.compile(r"^\d{1,4}\.\d{1,2}\.\d{2,4}$")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS semcache (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    qnorm        TEXT NOT NULL,
    qhash        TEXT NOT NULL,
    response     TEXT NOT NULL,
    meta         TEXT NOT NULL DEFAULT '{}',
    intent       TEXT NOT NULL DEFAULT 'opce',
    tokens       TEXT NOT NULL DEFAULT '[]',
    embedding    BLOB,
    embed_model  TEXT,
    embed_dim    INTEGER,
    created_ts   REAL NOT NULL,
    expires_ts   REAL NOT NULL,
    ttl          REAL NOT NULL,
    stale        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_semcache_qhash ON semcache(qhash);
CREATE INDEX IF NOT EXISTS idx_semcache_created ON semcache(created_ts DESC);
"""

_STALE_STATUS = {"stale", "wrong", "invalid", "withdrawn", "rejected"}


def normalize(text):
    """Deterministicka normalizacija upita (Gate 1 osnova)."""
    t = unicodedata.normalize("NFKC", str(text or ""))
    t = t.translate(_TRANSLIT).lower()
    t = _WS.sub(" ", t).strip()
    t = _TRAIL.sub("", t)
    return t


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canon_num(tok):
    """Kanonski zapis broja: 1.500 -> 1500, 2,5 -> 2.5, 15.11.2026 ostaje datum."""
    if not _PURE_NUM.match(tok):
        return tok
    if _DATE_TOK.match(tok):
        return tok
    t = tok
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            return t.replace(".", "").replace(",", ".")
        return t.replace(",", "")
    if "," in t:
        parts = t.split(",")
        if len(parts) > 2:
            if all(len(p) == 3 for p in parts[1:]):
                return "".join(parts)
            return parts[0] + "." + "".join(parts[1:])
        if len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) <= 3:
            return "".join(parts)  # BiH konvencija: 1,500 = hiljadu
        return t.replace(",", ".")
    if t.count(".") > 1:
        parts = t.split(".")
        if all(len(p) == 3 for p in parts[1:]):
            return "".join(parts)  # 15.000.000
        return parts[0] + "." + "".join(parts[1:])
    if "." in t:
        parts = t.split(".")
        if len(parts) == 2 and len(parts[1]) == 3:
            return "".join(parts)  # BiH konvencija: 1.500 = hiljadu
    return t


def extract_tokens(text):
    """Svi tokeni koji sadrze cifru: brojevi, sifre, ID-evi, datumi (kanonski)."""
    out = []
    for m in _DIGIT_TOKEN.finditer(normalize(text)):
        tok = m.group(0).strip("._/-")
        if tok:
            out.append(_canon_num(tok))
    return out


def _token_set(text):
    return frozenset(extract_tokens(text))


def _intent(text):
    try:
        import gama_intent
        return gama_intent.classify(text).get("intent") or "opce"
    except Exception:
        return "opce"


def _num_eq(a, b):
    try:
        return Decimal(a) == Decimal(b)
    except (InvalidOperation, ValueError):
        return a == b


def _http_embed(text, url=None, model=None, timeout=None):
    url = url or EMBED_URL
    model = model or EMBED_MODEL
    timeout = EMBED_TIMEOUT if timeout is None else timeout
    body = json.dumps({"model": model, "input": text}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    vec = data["data"][0]["embedding"]
    return [float(x) for x in vec]


def _pack(vec):
    return struct_pack(vec) if vec is not None else None


def struct_pack(vec):
    import struct
    return struct.pack("<%df" % len(vec), *[float(x) for x in vec])


def _unpack(blob, dim):
    if not blob:
        return None
    import struct
    if not dim:
        dim = len(blob) // 4
    try:
        return list(struct.unpack("<%df" % dim, blob[: dim * 4]))
    except Exception:
        return None


def _cosine(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


class GatedSemCache:
    """Semantic cache with 4 gates; nothing is served until all pass."""

    def __init__(self, db_path=None, embed_fn=None, threshold=None, ttl=None,
                 candidates=None, embed_url=None, embed_model=None, embed_timeout=None):
        self.db_path = db_path or DB_PATH
        self.threshold = DEFAULT_THRESHOLD if threshold is None else float(threshold)
        self.default_ttl = DEFAULT_TTL if ttl is None else float(ttl)
        self.candidates = DEFAULT_CANDIDATES if candidates is None else int(candidates)
        self.embed_url = embed_url or EMBED_URL
        self.embed_model = embed_model or EMBED_MODEL
        self.embed_timeout = EMBED_TIMEOUT if embed_timeout is None else float(embed_timeout)
        self._embed_fn = embed_fn if embed_fn is not None else self._remote_embed
        self._lock = threading.RLock()
        self._embed_cache = {}
        self._index = None
        self._data_version = None
        self._hits = 0
        self._misses = 0
        self._by_gate = {"1": 0, "2": 0}
        self._miss_by_gate = {"1": 0, "2": 0, "3": 0, "4": 0}
        self._fail_open = 0
        d = os.path.dirname(self.db_path)
        if d:
            os.makedirs(d, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, timeout=5, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    # ------------------------------------------------------------- embedding
    def _remote_embed(self, text):
        return _http_embed(text, self.embed_url, self.embed_model, self.embed_timeout)

    def _embed(self, text):
        """Return vector or None (fail-open: never throws)."""
        key = str(text or "").strip()
        if not key or self._embed_fn is None:
            return None
        hit = self._embed_cache.get(key)
        if hit is not None:
            return hit
        for attempt in (0, 1):
            try:
                vec = self._embed_fn(key)
                if not vec:
                    return None
                vec = [float(x) for x in vec]
                if len(self._embed_cache) > 1024:
                    self._embed_cache.clear()
                self._embed_cache[key] = vec
                return vec
            except Exception:
                if attempt == 0:
                    time.sleep(0.02)
                    continue
                self._fail_open += 1
                return None
        return None

    # ----------------------------------------------------------------- index
    def _row_entry(self, row):
        meta = {}
        try:
            meta = json.loads(row["meta"] or "{}")
        except Exception:
            meta = {}
        try:
            tokens = frozenset(json.loads(row["tokens"] or "[]"))
        except Exception:
            tokens = _token_set(row["qnorm"])
        vec = _unpack(row["embedding"], row["embed_dim"])
        return {
            "id": row["id"],
            "qnorm": row["qnorm"],
            "qhash": row["qhash"],
            "response": row["response"],
            "meta": meta,
            "intent": row["intent"] or "opce",
            "tokens": tokens,
            "vec": vec,
            "vec_np": _np.asarray(vec, dtype="float32") if (_np is not None and vec) else None,
            "created_ts": row["created_ts"],
            "expires_ts": row["expires_ts"],
            "ttl": row["ttl"],
            "stale": bool(row["stale"]),
        }

    def _load_index(self):
        rows = self._conn.execute(
            "SELECT * FROM semcache ORDER BY created_ts DESC LIMIT ?", (self.candidates,)
        ).fetchall()
        exact, items = {}, []
        for r in rows:
            e = self._row_entry(r)
            exact[e["qhash"]] = e
            if e["vec"] is not None:
                items.append(e)
        matrix = None
        if _np is not None and items and all(e["vec_np"] is not None for e in items):
            try:
                matrix = _np.stack([e["vec_np"] for e in items])
            except Exception:
                matrix = None
        self._index = {"exact": exact, "items": items, "matrix": matrix}
        try:
            self._data_version = self._conn.execute("PRAGMA data_version").fetchone()[0]
        except Exception:
            self._data_version = None

    def _ensure_index(self):
        if self._index is None:
            self._load_index()
            return
        try:
            dv = self._conn.execute("PRAGMA data_version").fetchone()[0]
        except Exception:
            dv = self._data_version
        if dv != self._data_version:
            self._load_index()

    def reload(self):
        with self._lock:
            self._load_index()

    # ------------------------------------------------------------------ gate4
    @staticmethod
    def _fresh_fail(entry, now):
        if entry["stale"]:
            return "stale-flag"
        if float(entry["expires_ts"]) < now:
            return "ttl-expired"
        meta = entry["meta"] or {}
        status = str(meta.get("brain_status") or meta.get("status") or "").strip().lower()
        if status in _STALE_STATUS:
            return "brain-status-%s" % status
        if meta.get("valid") is False:
            return "brain-invalid"
        return None

    # ------------------------------------------------------------------- put
    def put(self, query, response, meta=None, ttl=None):
        qn = normalize(query)
        if not qn:
            return {"ok": False, "id": None, "reason": "empty-query"}
        if response is None or str(response) == "":
            return {"ok": False, "id": None, "reason": "empty-response"}
        if meta is None:
            meta = {}
        elif not isinstance(meta, dict):
            return {"ok": False, "id": None, "reason": "bad-meta"}
        ttl = self.default_ttl if ttl is None else float(ttl)
        if ttl <= 0:
            return {"ok": False, "id": None, "reason": "bad-ttl"}

        toks = extract_tokens(query)
        if toks:
            rn = normalize(response)
            resp_tokens = set(extract_tokens(response))
            resp_nums = {t for t in resp_tokens if _PURE_NUM.match(t)}
            missing = []
            for t in toks:
                if _PURE_NUM.match(t):
                    if not any(_num_eq(t, r) for r in resp_nums):
                        missing.append(t)
                elif t in resp_tokens:
                    continue
                elif not re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(t), rn):
                    missing.append(t)
            if missing:
                return {"ok": False, "id": None,
                        "reason": "numeric-echo-missing:" + ",".join(sorted(set(missing))[:5])}

        vec = self._embed(query)
        intent = _intent(query)
        now = time.time()
        stale = 1 if meta.get("stale") is True else 0
        qh = _sha(qn)
        with self._lock:
            try:
                self._conn.execute("DELETE FROM semcache WHERE qhash=?", (qh,))
                cur = self._conn.execute(
                    "INSERT INTO semcache (qnorm, qhash, response, meta, intent, tokens, embedding,"
                    " embed_model, embed_dim, created_ts, expires_ts, ttl, stale)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (qn, qh, str(response), json.dumps(meta, default=str), intent,
                     json.dumps(sorted(set(toks))), _pack(vec),
                     self.embed_model if vec else None, len(vec) if vec else None,
                     now, now + ttl, ttl, stale),
                )
                self._conn.commit()
                rid = cur.lastrowid
            except Exception as exc:
                return {"ok": False, "id": None, "reason": "db-error:%s" % exc}
            self._load_index()
        return {"ok": True, "id": rid, "reason": "stored" + ("-stale" if stale else ""),
                "embedding": bool(vec), "intent": intent, "ttl": ttl}

    # ------------------------------------------------------------------- get
    def get(self, query):
        t0 = time.perf_counter()
        qn = normalize(query)
        if not qn:
            return None, self._miss_meta(0, 0.0, "empty-query", t0)
        with self._lock:
            self._ensure_index()
            now = time.time()
            exact = self._index["exact"].get(_sha(qn))
            exact_fail = None
            if exact is not None:
                fail = self._fresh_fail(exact, now)
                if fail is None:
                    return self._hit(exact, 1, 1.0, t0, time.perf_counter())
                exact_fail = (4, fail, 1.0)

        # embedding izvan lock-a (mreza do 1.5 s ne smije blokirati druge pozive)
        qvec = self._embed(query)
        if qvec is None:
            with self._lock:
                tg = time.perf_counter()
                if exact_fail is not None:
                    return None, self._miss_meta(4, exact_fail[2], exact_fail[1], t0, tg)
                return None, self._miss_meta(
                    2, 0.0, "embed-unavailable (fail-open: samo exact)", t0, tg)

        qintent = _intent(query)
        qtokens = _token_set(query)
        with self._lock:
            self._ensure_index()
            now = time.time()
            scored = self._score(qvec)
            best_sim = scored[0][1] if scored else 0.0
            fail = None
            for entry, sim in scored:
                if sim < self.threshold:
                    break
                if entry["intent"] != qintent:
                    fail = fail or (2, "intent-mismatch:%s!=%s" % (qintent, entry["intent"]), sim)
                    continue
                if entry["tokens"] != qtokens:
                    fail = fail or (3, "numeric-entity-mismatch", sim)
                    continue
                f4 = self._fresh_fail(entry, now)
                if f4 is not None:
                    fail = fail or (4, f4, sim)
                    continue
                return self._hit(entry, 2, sim, t0, time.perf_counter())
            tg = time.perf_counter()
            if fail is not None:
                return None, self._miss_meta(fail[0], fail[2], fail[1], t0, tg)
            if best_sim < self.threshold:
                return None, self._miss_meta(
                    2, best_sim, "below-threshold:%.4f<%.4f" % (best_sim, self.threshold), t0, tg)
            return None, self._miss_meta(2, best_sim, "no-candidate", t0, tg)

    def _score(self, qvec):
        items = self._index["items"]
        matrix = self._index["matrix"]
        out = []
        if _np is not None and matrix is not None and len(items) == len(matrix):
            q = _np.asarray(qvec, dtype="float32")
            qn_ = _np.linalg.norm(q)
            if qn_ == 0:
                return []
            norms = _np.linalg.norm(matrix, axis=1)
            denom = norms * qn_
            sims = (matrix @ q) / _np.where(denom == 0, 1.0, denom)
            for i, e in enumerate(items):
                out.append((e, float(sims[i])))
        else:
            for e in items:
                out.append((e, _cosine(qvec, e["vec"])))
        out.sort(key=lambda x: x[1], reverse=True)
        return out

    def _hit(self, entry, gate, sim, t0, t_gate=None):
        self._hits += 1
        self._by_gate[str(gate)] = self._by_gate.get(str(gate), 0) + 1
        meta = {
            "gate": gate,
            "sim": round(float(sim), 6),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 3),
            "id": entry["id"],
            "age_s": round(max(0.0, time.time() - entry["created_ts"]), 1),
            "reason": "hit",
        }
        if t_gate is not None:
            meta["gate_ms"] = round((time.perf_counter() - t_gate) * 1000, 3)
        return entry["response"], meta

    def _miss_meta(self, gate, sim, reason, t0, t_gate=None):
        self._misses += 1
        key = str(gate)
        if key in self._miss_by_gate:
            self._miss_by_gate[key] += 1
        meta = {
            "gate": gate,
            "sim": round(float(sim), 6),
            "latency_ms": round((time.perf_counter() - t0) * 1000, 3),
            "reason": reason,
        }
        if t_gate is not None:
            meta["gate_ms"] = round((time.perf_counter() - t_gate) * 1000, 3)
        return meta

    # ---------------------------------------------------------------- upkeep
    def mark_stale(self, query=None, entry_id=None):
        with self._lock:
            if entry_id is not None:
                cur = self._conn.execute("UPDATE semcache SET stale=1 WHERE id=?", (entry_id,))
            elif query is not None:
                cur = self._conn.execute(
                    "UPDATE semcache SET stale=1 WHERE qhash=?", (_sha(normalize(query)),))
            else:
                return 0
            self._conn.commit()
            self._load_index()
            return cur.rowcount

    def purge_expired(self, now=None):
        now = time.time() if now is None else float(now)
        with self._lock:
            cur = self._conn.execute("DELETE FROM semcache WHERE expires_ts < ?", (now,))
            self._conn.commit()
            if cur.rowcount:
                self._load_index()
            return cur.rowcount

    def stats(self):
        with self._lock:
            self._ensure_index()
            total = self._conn.execute("SELECT COUNT(*) FROM semcache").fetchone()[0]
            stale = self._conn.execute(
                "SELECT COUNT(*) FROM semcache WHERE stale=1").fetchone()[0]
        lookups = self._hits + self._misses
        return {
            "entries": int(total),
            "stale_entries": int(stale),
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / lookups, 4) if lookups else 0.0,
            "by_gate": dict(self._by_gate),
            "miss_by_gate": dict(self._miss_by_gate),
            "fail_open": self._fail_open,
            "threshold": self.threshold,
            "default_ttl": self.default_ttl,
            "db": self.db_path,
            "embed_model": self.embed_model,
        }

    def close(self):
        with contextlib.suppress(Exception):
            self._conn.close()


if __name__ == "__main__":
    import sys
    c = GatedSemCache()
    if len(sys.argv) > 1 and sys.argv[1] == "stats":
        print(json.dumps(c.stats(), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    q = " ".join(sys.argv[1:]) or "kolika je cijena artikla 10245"
    resp, meta = c.get(q)
    print(json.dumps({"query": q, "response": resp, "meta": meta}, ensure_ascii=False, indent=2))
