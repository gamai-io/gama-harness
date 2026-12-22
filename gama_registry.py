#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_registry.py — UNIFIED_REGISTRY_V1: jedan indeks nad SVIM alatima (native+MCP+eksterni) i SKILLOVIMA.
Hybrid retrieval: leksikalni (BM25-lite) + vektorski (bge-m3 :8064) fuzionisani RRF-om.
API: reg.build(items, use_cache=True) ; reg.search(q, k, kinds=('tool','skill')) ; reg.pick_tools(q, tools, k)

REGISTRY_CACHE_V1: build() kesira items+idf+doc-tokene u gama_registry_cache.json (compact).
Ako kes postoje i version-hash ulaza se poklapa -> build() UCITA kes umjesto ponovnog racunanja.
save_cache()/load_cache() su izlozeni; build(items, use_cache=False) forsira svjez izracun.
"""
import os, re, json, math, hashlib, threading

try:
    import requests
except Exception:
    requests = None

try:  # optional brzi JSON (isti format); fallback na stdlib json
    import orjson as _orjson
except Exception:
    _orjson = None


def _dumps_bytes(obj):
    if _orjson is not None:
        return _orjson.dumps(obj)
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _loads_bytes(b):
    if _orjson is not None:
        return _orjson.loads(b)
    return json.loads(b.decode("utf-8"))

EMBED_URL = os.environ.get("GAMA_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")
EMBED_MODEL = os.environ.get("GAMA_EMBED_MODEL", "bge-m3")
CACHE_VER = 1
CACHE_PATH = os.environ.get(
    "GAMA_REGISTRY_CACHE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "gama_registry_cache.json"),
)
_FOLD = str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d",
                       "Č": "c", "Ć": "c", "Ž": "z", "Š": "s", "Đ": "d"})
_WORD = re.compile(r"[a-z0-9]{3,}")
_STOP = set("i na u za se da je li sa od do po kao koji koja koje kako sta the a of to in on and or with".split())


def _fold(s):
    return (s or "").translate(_FOLD).lower()


def _toks(s):
    return [w for w in _WORD.findall(_fold(s)) if w not in _STOP]


def _cache_enabled():
    v = str(os.environ.get("GAMA_REGISTRY_CACHE_ENABLE", "1")).lower()
    return v not in ("0", "false", "off", "no")


def _norm_items(items):
    """Filtriraj (mora imati name) i normalizuj u tuple [kind,name,desc,id]."""
    out = []
    for it in (items or []):
        if not it.get("name"):
            continue
        out.append((str(it.get("kind") or ""), str(it.get("name") or ""),
                    str(it.get("desc") or ""), str(it.get("id") or "")))
    return out


def _version_hash(norm):
    """Stabilan hash ulaza; mijenja se ako se bilo koje ime/opis/kind/id promijeni."""
    h = hashlib.sha1()
    h.update(("REGISTRY_CACHE_V%d|" % CACHE_VER).encode("utf-8"))
    for kind, name, desc, id_ in norm:
        h.update(b"\x1e")
        h.update("\x1f".join((kind, name, desc, id_)).encode("utf-8"))
    return h.hexdigest()


class Registry:
    def __init__(self):
        self.items = []          # {kind,name,desc,id}
        self.idf = {}
        self.doc = []            # set of tokens per item
        self.vecs = []           # list of vectors (or None)
        self.ready = False
        self.vready = False
        self.lock = threading.Lock()
        self._version_hash = ""  # REGISTRY_CACHE_V1
        self._from_cache = False

    def build(self, items, use_cache=True):
        norm = _norm_items(items)
        vhash = _version_hash(norm)
        # REGISTRY_CACHE_V1: pokusaj ucitati kes (isti ulaz) prije skupog racunanja
        if use_cache and _cache_enabled():
            if self.load_cache(expected_hash=vhash):
                return self
        with self.lock:
            self.items = [{"kind": k, "name": n, "desc": d, "id": i} for (k, n, d, i) in norm]
            self.doc = [set(_toks((it.get("name") or "") + " " + (it.get("desc") or ""))) for it in self.items]
            n = max(1, len(self.items))
            df = {}
            for d in self.doc:
                for w in d:
                    df[w] = df.get(w, 0) + 1
            self.idf = {w: math.log(1 + n / (1 + c)) for w, c in df.items()}
            self.ready = True
            self.vecs = [None] * len(self.items)
            self.vready = False
            self._version_hash = vhash
            self._from_cache = False
        # snimi kes van locka (save_cache sam uzima lock)
        if _cache_enabled():
            try:
                self.save_cache()
            except Exception:
                pass
        return self

    def save_cache(self, where=None):
        """REGISTRY_CACHE_V1: serijalizuj items+idf+doc u compact JSON (atomski preko tmp+replace)."""
        with self.lock:
            if not self.ready:
                return False
            payload = {
                "ver": CACHE_VER,
                "hash": self._version_hash,
                "n": len(self.items),
                "items": [[it.get("kind", ""), it.get("name", ""), it.get("desc", ""), str(it.get("id", ""))]
                          for it in self.items],
                "idf": self.idf,
                "doc": [sorted(d) for d in self.doc],
            }
        path = where or CACHE_PATH
        try:
            tmp = "%s.tmp.%d" % (path, os.getpid())
            with open(tmp, "wb") as f:
                f.write(_dumps_bytes(payload))
            os.replace(tmp, path)
            return True
        except Exception:
            return False

    def load_cache(self, expected_hash=None, where=None):
        """REGISTRY_CACHE_V1: ucita kes ako postoji, iste verzije i (ako je zadat) istog hash-a ulaza."""
        path = where or CACHE_PATH
        try:
            with open(path, "rb") as f:
                c = _loads_bytes(f.read())
        except Exception:
            return False
        try:
            if not isinstance(c, dict) or c.get("ver") != CACHE_VER:
                return False
            if expected_hash is not None and c.get("hash") != expected_hash:
                return False
            rows = c.get("items") or []
            items = []
            for row in rows:
                row = list(row) + ["", "", "", ""]
                items.append({"kind": row[0], "name": row[1], "desc": row[2], "id": row[3]})
            doc = [set(t) for t in (c.get("doc") or [])]
            if len(items) != len(doc):
                return False
            idf = {w: float(v) for w, v in (c.get("idf") or {}).items()}
            with self.lock:
                self.items = items
                self.doc = doc
                self.idf = idf
                self.ready = True
                self.vecs = [None] * len(items)
                self.vready = False
                self._version_hash = c.get("hash") or ""
                self._from_cache = True
            return True
        except Exception:
            return False

    def embed(self, texts):
        if requests is None or not texts:
            return None
        try:
            r = requests.post(EMBED_URL, json={"model": EMBED_MODEL, "input": texts}, timeout=30)
            r.raise_for_status()
            data = (r.json() or {}).get("data") or []
            out = []
            for it in data:
                v = it.get("embedding")
                if v:
                    nrm = math.sqrt(sum(x * x for x in v)) or 1.0
                    out.append([x / nrm for x in v])
                else:
                    out.append(None)
            return out if len(out) == len(texts) else None
        except Exception:
            return None

    def build_vectors(self, batch=64):
        if not self.ready or self.vready:
            return
        try:
            maxn = int(os.environ.get("GAMA_REG_VEC_MAX", "2000"))
        except Exception:
            maxn = 2000
        maxn = max(0, min(maxn, len(self.items)))
        texts = [((it.get("name") or "") + ". " + (it.get("desc") or ""))[:1000] for it in self.items]
        self.vecs = [None] * len(self.items)
        done = 0
        for i in range(0, maxn, batch):
            chunk = texts[i:i + batch]
            vs = self.embed(chunk)
            if not vs:
                return  # embed nedostupan -> ostaje lexical
            for k in range(len(vs)):
                if i + k < len(self.vecs):
                    self.vecs[i + k] = vs[k]
            done += len(vs)
        if done > 0:
            self.vready = True

    def _lex(self, q, kinds=None):
        qt = set(_toks(q))
        if not qt:
            return []
        out = []
        for i, d in enumerate(self.doc):
            if kinds and self.items[i].get("kind") not in kinds:
                continue
            s = 0.0
            nm = _toks(self.items[i].get("name") or "")
            nmt = set(nm)
            for w in qt:
                if w in d:
                    s += (2.5 if w in nmt else 1.0) * self.idf.get(w, 1.0)
            if s > 0:
                out.append((s, i))
        out.sort(reverse=True)
        return out

    def _vec(self, q, kinds=None):
        if not self.vready:
            return []
        qv = self.embed([q])
        if not qv or not qv[0]:
            return []
        qv = qv[0]
        out = []
        for i, v in enumerate(self.vecs):
            if v is None:
                continue
            if kinds and self.items[i].get("kind") not in kinds:
                continue
            out.append((sum(a * b for a, b in zip(qv, v)), i))
        out.sort(reverse=True)
        return out

    def search(self, q, k=10, kinds=None):
        if not self.ready:
            return []
        lex = self._lex(q, kinds)
        vec = self._vec(q, kinds)
        rrf = {}
        for rank, (_, i) in enumerate(lex[:60]):
            rrf[i] = rrf.get(i, 0.0) + 1.0 / (60 + rank)
        for rank, (_, i) in enumerate(vec[:60]):
            rrf[i] = rrf.get(i, 0.0) + 1.0 / (60 + rank)
        # ako nema vektora, koristi lex score
        if not vec:
            for s, i in lex[:k]:
                rrf[i] = rrf.get(i, 0.0) + s / 100.0
        top = sorted(rrf.items(), key=lambda x: x[1], reverse=True)[:k]
        return [dict(self.items[i], score=round(sc, 5)) for i, sc in top]

    def pick_tools(self, q, tools, k=32, core=()):
        """Vrati podskup tool-shema (core + najbolji iz registra)."""
        names = {t.get("function", {}).get("name"): t for t in tools}
        sel, have = [], set()
        for c in core:
            if c in names and c not in have:
                sel.append(names[c]); have.add(c)
        for r in self.search(q, k=max(1, k), kinds=("tool",)):
            if r["name"] in names and r["name"] not in have:
                sel.append(names[r["name"]]); have.add(r["name"])
        return sel if sel else tools


_REG = Registry()


def get():
    return _REG


def reset():
    global _REG
    _REG = Registry()
    return _REG
