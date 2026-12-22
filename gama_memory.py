#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_memory.py -- JEDAN jedinstveni memorijski facade za GAMA harness.

Spaja (fuzija) cetiri skladista u jedan API:
  * brain       :8065   GET /search?q=&k=      + POST /write {"topic","fact","kind","agent"}
  * claude-mem  :37777  GET /api/observations?q=&limit=   (fallback GET /api/search?query=)
  * CBR cases   /opt/gama-harness/gamacode/cases.db (sqlite tabela `cases`)
  * skillmem    gama_skillmem (harness_mem.db tabela `mem`) + skill_best

Javni API:
  recall(query, k=6)                          -> [{text, source, score}]   (leksikalno + opc. embedding, sha1 dedup, RRF)
  remember(text, kind="fact", topic=None, source="harness", dry=False)
                                              -> upis u brain + append ~/.agents/memory/transakcije/<date>.md (dedup, secret guard)
  stats()                                     -> pregled dostupnosti svih skladista

Rangiranje: Reciprocal Rank Fusion (RRF, k=60) preko rang-lista svakog skladista;
embedding (ako je :8064 dostupan) dodaje se kao JOS JEDNA rang-lista (semanticki skor).

Defanzivno: SVAKI eksterni poziv je umotan, timeout ~6s, funkcija NIKAD ne puca.
Samo stdlib + opcioni `requests`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time

try:
    import requests as _rq  # opciono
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

# ------------------------------------------------------------------ config
BRAIN_URL = os.environ.get("GAMA_BRAIN_URL", "http://127.0.0.1:8065").rstrip("/")
CLAUDEMEM_URL = os.environ.get("GAMA_CLAUDEMEM_URL", "http://127.0.0.1:37777").rstrip("/")
EMBED_URL = os.environ.get("GAMA_EMBED_URL", "http://127.0.0.1:8064/v1/embeddings")
EMBED_MODEL = os.environ.get("GAMA_EMBED_MODEL", "bge-m3")
_CASES_DB_DEFAULT = os.path.join(os.environ.get("GAMA_SHARED_ROOT"), "gamacode", "cases.db") if os.environ.get("GAMA_SHARED_ROOT") else "/opt/gama-harness/gamacode/cases.db"
CASES_DB = os.environ.get("GAMA_CASES_DB", _CASES_DB_DEFAULT)
SKILLMEM_DB = os.environ.get("GAMA_MEM_DB", os.path.expanduser("~/workspace/harness_mem.db"))
MEMORY_DIR = os.environ.get("GAMA_MEMORY_DIR", os.path.expanduser("~/.agents/memory"))
TIMEOUT = float(os.environ.get("GAMA_MEMORY_TIMEOUT", "3") or 3)          # citanje/health
WRITE_TIMEOUT = float(os.environ.get("GAMA_MEMORY_WRITE_TIMEOUT", "25") or 25)  # brain /write embeduje (~12s)
RRF_K = int(os.environ.get("GAMA_MEMORY_RRF_K", "60") or 60)

# observabilnost pozadinskog brain upisa
_LAST_BRAIN_WRITE = {"state": "idle", "ts": 0.0, "resp": None}
_last_brain_thread = None

# ------------------------------------------------------------------ helpers
_WS = re.compile(r"\s+")
_TOK = re.compile(r"[A-Za-z0-9]{3,}")
_FOLD = str.maketrans({"č": "c", "ć": "c", "ž": "z", "š": "s", "đ": "d",
                       "Č": "c", "Ć": "c", "Ž": "z", "Š": "s", "Đ": "d"})

# tajne / kljucevi / tokeni -> NIKAD se ne pamte
_SECRET = re.compile(
    r"(sk-[A-Za-z0-9_\-]{12,}"
    r"|oc_sk_[A-Za-z0-9_\-]{8,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|xox[baprs]-[A-Za-z0-9\-]{10,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,}"
    r"|\b(?:password|passwd|pwd|secret|api[_-]?key|token|pass)\b\s*[:=]\s*\S{6,}"
    r")", re.I)

# mock hook za self-test (url-substring -> objekat)
_MOCK: dict = {}


def _norm(t) -> str:
    return _WS.sub(" ", str(t or "").strip().lower())


def _sha1(t) -> str:
    return hashlib.sha1(_norm(t).encode("utf-8", "replace")).hexdigest()


def _fold(s) -> str:
    return str(s or "").translate(_FOLD)


def _toks(s) -> list:
    return [w.lower() for w in _TOK.findall(_fold(s)) if len(w) >= 3]


def _jaccard(a, b) -> float:
    try:
        a, b = set(a), set(b)
        if not a or not b:
            return 0.0
        return len(a & b) / float(len(a | b))
    except Exception:
        return 0.0


def _looks_secret(t) -> bool:
    try:
        return bool(_SECRET.search(str(t or "")))
    except Exception:
        return False


def _q(s) -> str:
    try:
        import urllib.parse
        return urllib.parse.quote(str(s)[:300])
    except Exception:
        return str(s)[:300]


def _http(url, method="GET", payload=None, timeout=None):
    """Jedini izlaz u mrezu. Vraca parsiran JSON ili None. NIKAD ne puca."""
    timeout = timeout or TIMEOUT
    try:
        for key, val in _MOCK.items():
            if key in url:
                return val
    except Exception:
        pass
    hdrs = {"Content-Type": "application/json"}
    try:
        if _brain_auth is not None and (url == BRAIN_URL or url.startswith(BRAIN_URL + "/")):
            hdrs.update(_brain_auth.brain_headers())
    except Exception:
        pass
    if _rq is not None:
        try:
            if method == "GET":
                r = _rq.get(url, timeout=timeout, headers=hdrs)
            else:
                r = _rq.post(url, json=payload, timeout=timeout, headers=hdrs)
            r.raise_for_status()
            return r.json()
        except Exception:
            return None
    try:  # stdlib fallback
        import urllib.request
        data = None if method == "GET" else json.dumps(payload or {}).encode("utf-8")
        req = urllib.request.Request(url, data=data,
                                     headers=hdrs,
                                     method=method)
        with urllib.request.urlopen(req, timeout=timeout) as f:
            return json.loads(f.read().decode("utf-8", "replace"))
    except Exception:
        return None


def _embed(texts):
    """Batched embedding poziv. Vraca listu vektora (moze sadrzati None) ili None."""
    try:
        if not texts:
            return None
        j = _http(EMBED_URL, "POST",
                  {"model": EMBED_MODEL, "input": [str(t)[:2000] for t in texts]})
        data = (j or {}).get("data")
        if not isinstance(data, list) or not data:
            return None
        out = []
        for d in data:
            v = d.get("embedding") if isinstance(d, dict) else None
            out.append([float(x) for x in v] if isinstance(v, list) and v else None)
        return out if any(out) else None
    except Exception:
        return None


def _cos(a, b) -> float:
    try:
        if not a or not b:
            return 0.0
        n = min(len(a), len(b))
        dot = sum(a[i] * b[i] for i in range(n))
        na = math.sqrt(sum(x * x for x in a[:n]))
        nb = math.sqrt(sum(x * x for x in b[:n]))
        return dot / (na * nb) if na and nb else 0.0
    except Exception:
        return 0.0


def _sqlite_count(db, table):
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=4)
        n = con.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
        con.close()
        return n
    except Exception:
        return None


# ------------------------------------------------------------------ stores
def _hit_days_old(text, ref):
    """RECENCY_EXACT_BOOST_V1: starost u danima iz [YYYY-MM-DD] u tekstu ili iz putanje ref."""
    ds = None
    m = re.search(r"\[(\d{4}-\d{2}-\d{2})\]", str(text) or "")
    if not m:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", str(ref) or "")
    if m:
        try:
            ds = time.mktime(time.strptime(m.group(1), "%Y-%m-%d"))
        except Exception:
            ds = None
    if ds is None:
        return 3650.0
    return max(0.0, (time.time() - ds) / 86400.0)


def _rerank_brain(hits, q, k):
    """Recency + exact-token boost: noviji zapisi i oni koji TACNO sadrze upitne tokene idu gore.
    Ne gubi originalni redoslijed (rank_bonus), samo ga koriguje."""
    try:
        toks = set(_toks(q))
    except Exception:
        toks = set()
    now = time.time()
    n = max(1, len(hits))
    scored = []
    for idx, h in enumerate(hits):
        if not isinstance(h, dict):
            continue
        t = str(h.get("text") or "")
        base = float(h.get("score") or 0.0)
        rec = _hit_days_old(t, h.get("ref"))
        rec_bonus = 0.60 * (1.0 / (1.0 + rec / 30.0))       # svjeze ~0.60, mjesec ~0.30, staro ~0
        tl = _fold(t.lower())
        exact = sum(1 for w in toks if w in tl)
        exact_bonus = min(0.40, 0.15 * exact)               # svaki pogodak +0.15 (max 0.40)
        rank_bonus = 0.10 * (1.0 - idx / float(n))          # blagi uticaj originalnog ranga
        scored.append((base + rec_bonus + exact_bonus + rank_bonus, idx, h))
    if not scored:
        return hits[:int(k)]
    scored.sort(key=lambda x: (-x[0], x[1]))
    out = [h for _, _, h in scored][:int(k)]
    # RERANK_ENGINE_WIRE_V1 (2026-11-18): cross-encoder (:8391) preuredi kandidate; fail-open.
    try:
        import urllib.request
        if (os.environ.get("GAMA_BRAIN_RERANK", "1").strip().lower() not in ("0", "false", "off", "no")
                and len(out) > 1):
            body = json.dumps({"query": q, "docs": [str(h.get("text") or "")[:900] for h in out],
                               "top": len(out)}).encode("utf-8")
            req = urllib.request.Request(
                os.environ.get("GAMA_RERANK_URL", "http://127.0.0.1:8391").rstrip("/") + "/rerank",
                data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=4.0) as r:
                d = json.loads(r.read().decode("utf-8"))
            order = [i for i in (d.get("order") or []) if isinstance(i, int) and 0 <= i < len(out)]
            scs = d.get("scores") or []
            if order:
                new = []
                for i in order:
                    h = dict(out[i])
                    if isinstance(scs, list) and i < len(scs):
                        try:
                            h["rerank"] = round(float(scs[i]), 4)
                        except Exception:
                            pass
                    new.append(h)
                out = new[:int(k)]
    except Exception:
        pass
    return out


def _from_brain(q, k):
    kk = int(k)
    # RECENCY_EXACT_BOOST_V1: uzmi vise kandidata pa rerangiraj (recency + exact token)
    top = max(kk + 8, kk * 3)
    hits = None
    # BRAIN_CACHE_V1: L1/L2/semantic kes ispred mreze (fail-open; _MOCK ima prioritet)
    if not _MOCK and os.environ.get("GAMA_BRAIN_CACHE", "1") != "0":
        try:
            import gama_brain_cache as _bcache
            j = _bcache.search(q, k=top)
            if isinstance(j, dict) and isinstance(j.get("hits"), list):
                hits = j["hits"]
        except Exception:  # noqa: BLE001 - kes nikad ne smije srusiti recall
            hits = None
    if hits is None:
        j = _http("%s/search?q=%s&k=%d" % (BRAIN_URL, _q(q), top))
        hits = (j or {}).get("hits") or []
    hits = [h for h in hits if isinstance(h, dict)]
    hits = _rerank_brain(hits, q, kk)
    out = []
    for h in hits:
        t = str(h.get("text") or "").strip()
        if t:
            out.append({"text": t, "source": "brain:" + str(h.get("kind") or "?")})
    return out


def _from_claude_mem(q, k):
    j = _http("%s/api/observations?q=%s&limit=%d" % (CLAUDEMEM_URL, _q(q), int(k)))
    items = (j or {}).get("items")
    out = []
    if isinstance(items, list) and items:
        for it in items:
            if not isinstance(it, dict):
                continue
            title = str(it.get("title") or "").strip()
            sub = str(it.get("subtitle") or it.get("narrative") or "").strip()
            txt = (title + (": " + sub if sub else "")).strip()
            if txt:
                out.append({"text": txt, "source": "claude-mem"})
        return out
    # fallback: tekstualni /api/search
    j2 = _http("%s/api/search?query=%s&limit=%d" % (CLAUDEMEM_URL, _q(q), int(k)))
    for c in (j2 or {}).get("content") or []:
        t = str((c or {}).get("text") or "").strip()
        if t:
            out.append({"text": t, "source": "claude-mem"})
    return out


def _from_cbr(q, k):
    out = []
    toks = set(_toks(q))
    if not toks:
        return out
    try:
        con = sqlite3.connect("file:%s?mode=ro" % CASES_DB, uri=True, timeout=4)
        rows = con.execute(
            "SELECT goal, intent, steps_json, ok FROM cases WHERE ok>0 "
            "ORDER BY ts DESC LIMIT 2000").fetchall()
        con.close()
    except Exception:
        return out
    scored = []
    for goal, intent, steps, _ok in rows:
        g = "%s %s" % (goal or "", intent or "")
        j = _jaccard(toks, set(_toks(g)))
        if j > 0:
            scored.append((j, str(goal or "").strip(), str(steps or "")))
    scored.sort(key=lambda x: -x[0])
    for j, goal, steps in scored[: max(k, 4)]:
        if goal:
            out.append({"text": "RECEPT: %s => %s" % (goal, steps[:300]), "source": "cbr"})
    return out


def _from_skillmem(q, k):
    out = []
    try:
        import gama_skillmem as SM
        try:
            for s in (SM.skill_best(q, k=min(int(k), 3)) or []):
                nm = (s or {}).get("name")
                if nm:
                    out.append({"text": "SKILL %s: %s" % (nm, str(s.get("summary") or "")[:220]),
                                "source": "skill"})
        except Exception:
            pass
        try:
            for m in (SM.mem_recall(q, int(k)) or []):
                t = (m or {}).get("text")
                if t:
                    out.append({"text": t, "source": "skillmem"})
        except Exception:
            pass
        try:
            r = SM.cbr_recall(q)
            if r and r.get("steps"):
                out.append({"text": "RECEPT: %s => %s" % (str(r.get("goal") or ""),
                            json.dumps(r.get("steps"), ensure_ascii=False)[:300]),
                            "source": "skillmem"})
        except Exception:
            pass
        return out
    except Exception:
        pass
    # fallback: direktno iz harness_mem.db (leksikalno)
    try:
        toks = set(_toks(q))
        if not toks:
            return out
        con = sqlite3.connect("file:%s?mode=ro" % SKILLMEM_DB, uri=True, timeout=4)
        rows = con.execute("SELECT text FROM mem ORDER BY ts DESC LIMIT 2000").fetchall()
        con.close()
        scored = []
        for (t,) in rows:
            t = str(t or "").strip()
            if t:
                j = _jaccard(toks, set(_toks(t)))
                if j > 0:
                    scored.append((j, t))
        scored.sort(key=lambda x: -x[0])
        for _j, t in scored[: max(k, 4)]:
            out.append({"text": t, "source": "skillmem"})
    except Exception:
        pass
    return out


# ------------------------------------------------------------------ recall
def _safe_store(fn, q, per):
    try:
        return fn(q, per) or []
    except Exception:
        return []


def recall(query, k=6):
    """Fuzija svih skladista: sha1 dedup + RRF (+ opc. embedding). Vraca [{text,source,score}]."""
    try:
        q = str(query or "").strip()
        if not q:
            return []
        per = max(int(k) * 2, 8)
        fns = (_from_brain, _from_claude_mem, _from_cbr, _from_skillmem)
        # MEM_RECALL_CODE_SLIM_V1 (2026-12-07, HANG_DUMP: _from_skillmem.mem_recall radio
        # "SELECT id,text,vec_json FROM mem ORDER BY ts DESC LIMIT 5000" pred svaki poziv
        # i trosio 300+ s). Za kod zadatke memorija o floti/istoriji nije potrebna -> samo
        # najbrze skladiste, bez skillmem vektora.
        _fast_only = str(os.environ.get("GAMA_MEM_FAST_ONLY", "0")).strip().lower() in ("1","true","on","yes")
        try:
            if not _fast_only and _re.search(r"(?:^|\s)(?:/\S+/|\S+\.py\b)", q) and len(q) > 400:
                _fast_only = True
        except Exception:
            pass
        if _fast_only:
            fns = (_from_brain,)

        agg = {}  # sha1 -> {text, source, rrf}
        # PARALLEL_STORES_V1: pozovi sva skladista paralelno (inače do 4x6s po turnu)
        import concurrent.futures as _cf
        try:
            with _cf.ThreadPoolExecutor(max_workers=len(fns)) as _ex:
                _res = list(_ex.map(lambda f: _safe_store(f, q, per), fns))
        except Exception:
            _res = [ _safe_store(f, q, per) for f in fns ]
        for lst in _res:
            rank = 0
            seen = set()
            for it in lst:
                if not isinstance(it, dict):
                    continue
                t = str(it.get("text") or "").strip()
                if not t:
                    continue
                h = _sha1(t)
                if h in seen:          # duplikat unutar iste liste
                    continue
                seen.add(h)
                rank += 1
                e = agg.get(h)
                if e is None:
                    agg[h] = {"text": t, "source": it.get("source") or "?", "rrf": 0.0}
                    e = agg[h]
                elif len(t) > len(e["text"]):   # zadrzi bogatiji tekst
                    e["text"] = t
                e["rrf"] += 1.0 / (RRF_K + rank)

        items = list(agg.values())
        # embedding = dodatna rang-lista (opt-in; default OFF da ne usporava svaki turn)
        try:
            if len(items) >= 1 and str(os.environ.get("GAMA_MEM_EMBED", "0")).lower() in ("1", "true", "on", "yes"):
                vecs = _embed([q] + [e["text"][:1000] for e in items])
                if vecs and vecs[0]:
                    qv = vecs[0]
                    sims = []
                    for i, e in enumerate(items):
                        v = vecs[i + 1] if (i + 1) < len(vecs) else None
                        sims.append((_cos(qv, v), e))
                    sims.sort(key=lambda x: -x[0])
                    for rank, (sc, e) in enumerate(sims, start=1):
                        if sc > 0.15:
                            e["rrf"] += 0.7 / (RRF_K + rank)
                            e["sem"] = round(sc, 4)
        except Exception:
            pass

        items.sort(key=lambda e: -e["rrf"])
        mx = items[0]["rrf"] if items else 0.0
        return [{"text": e["text"], "source": e["source"],
                 "score": round(e["rrf"] / mx, 4) if mx else 0.0}
                for e in items[: int(k)]]
    except Exception:
        return []


# ------------------------------------------------------------------ remember
def _brain_write_async(topic, fact, kind, source):
    """Brain /write u pozadinskom thread-u (endpoint embeduje ~12s, ne smijemo blokirati harness).
    Rezultat u _LAST_BRAIN_WRITE; cekaj sa flush()."""
    global _last_brain_thread
    _LAST_BRAIN_WRITE.update({"state": "running", "ts": time.time(), "resp": None})

    def _run():
        try:
            r = _http("%s/write" % BRAIN_URL, "POST",
                      {"topic": topic, "fact": fact, "kind": kind, "agent": source},
                      timeout=WRITE_TIMEOUT)
            ok = bool(r) and (r.get("ok") is not False)
            _LAST_BRAIN_WRITE.update({"state": "ok" if ok else "err",
                                      "ts": time.time(), "resp": r})
        except Exception as e:
            _LAST_BRAIN_WRITE.update({"state": "err", "ts": time.time(),
                                      "resp": "%s: %s" % (type(e).__name__, e)})

    try:
        t = threading.Thread(target=_run, daemon=True)
        t.start()
        _last_brain_thread = t
        return True
    except Exception:
        return False


def flush(timeout=None):
    """Sacekaj zadnji pozadinski brain upis (za test/verifikaciju). Vraca _LAST_BRAIN_WRITE."""
    try:
        th = _last_brain_thread
        if th is not None:
            th.join(timeout if timeout is not None else WRITE_TIMEOUT + 2)
    except Exception:
        pass
    return dict(_LAST_BRAIN_WRITE)


def _guess_topic(t):
    m = _toks(t)
    return m[0] if m else "opce"


def _hash_present(h):
    mark = "sha:" + h
    try:
        for sub in ("transakcije", "gama"):
            d = os.path.join(MEMORY_DIR, sub)
            if not os.path.isdir(d):
                continue
            for fn in os.listdir(d):
                if not fn.endswith(".md"):
                    continue
                try:
                    with open(os.path.join(d, fn), encoding="utf-8", errors="replace") as f:
                        if mark in f.read():
                            return True
                except Exception:
                    continue
    except Exception:
        pass
    return False


def remember(text, kind="fact", topic=None, source="harness", dry=False):
    """Upisi tekst u brain (:8065 /write) I u dnevnik ~/.agents/memory/transakcije/<date>.md.
    Dedup po sha1; tajne/kljucevi se preskacu. `dry=True` samo simulira (bez upisa)."""
    try:
        t = str(text or "").strip()
        if not t:
            return {"ok": False, "err": "empty"}
        if _looks_secret(t):
            return {"ok": False, "skipped": "secret"}
        h = _sha1(t)
        if _hash_present(h):
            return {"ok": False, "skipped": "duplicate", "hash": h}
        topic = str(topic or _guess_topic(t)).strip() or "opce"
        line = "- [%s] [%s]: %s <!--sha:%s-->" % (
            time.strftime("%Y-%m-%d"), source, t.replace("\n", " ").strip(), h)
        if dry:
            return {"ok": True, "dry": True, "hash": h, "topic": topic, "line": line}

        wrote = {}
        # brain /write: async (embeduje ~12s). Kratki fakti (<20 znakova) se odbijaju -> samo dnevnik.
        if len(t) < 20:
            wrote["brain"] = "skip:short(<20)"
        else:
            wrote["brain"] = "async" if _brain_write_async(topic, t, kind, source) else False
        try:
            d = os.path.join(MEMORY_DIR, "transakcije")
            os.makedirs(d, exist_ok=True)
            fp = os.path.join(d, time.strftime("%Y-%m-%d") + ".md")
            with open(fp, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            wrote["journal"] = fp
        except Exception:
            wrote["journal"] = False
        return {"ok": True, "hash": h, "topic": topic, "kind": kind, "wrote": wrote}
    except Exception as e:
        return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}


# ------------------------------------------------------------------ stats
def stats():
    out = {"ts": time.time()}
    try:
        j = _http("%s/stats" % BRAIN_URL)
        out["brain"] = {"reachable": bool(j), "total": (j or {}).get("total"),
                        "embedded": (j or {}).get("embedded")}
    except Exception:
        out["brain"] = {"reachable": False}
    try:
        j = _http("%s/health" % CLAUDEMEM_URL)
        out["claude_mem"] = {"reachable": bool(j), "status": (j or {}).get("status")}
    except Exception:
        out["claude_mem"] = {"reachable": False}
    out["cbr_cases"] = _sqlite_count(CASES_DB, "cases")
    out["skillmem"] = _sqlite_count(SKILLMEM_DB, "mem")
    try:
        out["embeddings"] = {"reachable": _embed(["ping"]) is not None}
    except Exception:
        out["embeddings"] = {"reachable": False}
    try:
        fp = os.path.join(MEMORY_DIR, "transakcije", time.strftime("%Y-%m-%d") + ".md")
        out["journal_today"] = os.path.basename(fp) if os.path.exists(fp) else None
    except Exception:
        out["journal_today"] = None
    out["last_brain_write"] = _LAST_BRAIN_WRITE.get("state")
    return out


# ------------------------------------------------------------------ self-test
def _selftest(verbose=True):
    def p(*a):
        if verbose:
            print(*a)
    results = {"mock": {}, "real": {}, "guards": {}}

    # ---- 1) MOCK: fuzija, dedup, RRF (bez mreze, bez upisa)
    saved = dict(_MOCK)
    _saved_sm = globals().get("_from_skillmem")
    try:
        _MOCK.clear()
        # isti tekst u brain i claude-mem -> MORA se spojiti u JEDAN (sha1 dedup)
        SAME = "Dedup test quote ACME Example 1200 USD"
        _MOCK["8065/search"] = {"hits": [
            {"text": SAME, "kind": "memory"},
            {"text": "Samo u brainu: zaliha pjeskarica", "kind": "znanje"}]}
        _MOCK["37777/api/observations"] = {"items": [
            {"title": SAME},                       # bez subtitle-a -> identican tekst
            {"title": "Samo u claude-mem: sesija aktivna"}]}
        _MOCK["8064"] = None                       # embeddings iskljuceni u mock fazi

        # izoluj CBR/skillmem (deterministicki mock): prazni
        globals()["_from_skillmem"] = lambda q, k: []
        g_cases = globals()["CASES_DB"]
        globals()["CASES_DB"] = "/nonexistent/cases.db"
        res = recall("ponuda ACME", k=5)
        globals()["CASES_DB"] = g_cases

        texts = [r["text"] for r in res]
        dup = texts.count(SAME)
        results["mock"] = {
            "n": len(res), "same_text_occurrences": dup,
            "unique_ok": len(res) == 3,
            "dedup_ok": dup == 1,
            "top": res[0] if res else None,
        }
        p("[mock] recall ->", json.dumps(res, ensure_ascii=False)[:600])
        p("[mock]   unique==3:", len(res) == 3, "| sha1 dedup (SAME once):", dup == 1)

        # secret guard + dedup (dry, bez upisa)
        g1 = remember("password=SuperSecret123", dry=True)
        g2 = remember("GAMA je sistemski brend", dry=True)
        g3 = remember("GAMA je sistemski brend", dry=True)
        results["guards"] = {"secret": g1, "ok": g2, "repeat": g3}
        p("[guards] secret ->", g1)
        p("[guards] normal ->", g2)
        assert g1.get("skipped") == "secret", "secret guard"
        assert g2.get("ok") and g2.get("dry"), "normal dry write"
        p("[guards] PASS")
    except Exception as e:
        results["mock"]["error"] = "%s: %s" % (type(e).__name__, e)
        p("[mock] ERROR", e)
    finally:
        _MOCK.clear()
        _MOCK.update(saved)
        if _saved_sm is not None:
            globals()["_from_skillmem"] = _saved_sm

    # ---- 2) REAL: stvarni endpointi (ako dostupni)
    try:
        st = stats()
        results["stats"] = st
        p("[real] stats ->", json.dumps(st, ensure_ascii=False)[:500])
        r = recall("ponuda ACME Example", k=6)
        results["real"]["recall"] = r
        p("[real] recall n=%d" % len(r))
        for it in r:
            p("   -", it["source"], "|", round(it["score"], 3), "|", it["text"][:90])
    except Exception as e:
        results["real"]["error"] = "%s: %s" % (type(e).__name__, e)
        p("[real] ERROR", e)

    # ---- 3) opcioni stvarni upis (samo ako je eksplicitno dozvoljeno)
    if os.environ.get("GAMA_MEMORY_SELFTEST_WRITE") == "1":
        try:
            w = remember("gama_memory self-test upis %s" % int(time.time()),
                         kind="lesson", topic="gama-memory-selftest", source="selftest")
            fw = flush()
            results["write"] = {"remember": w, "brain_flush": fw}
            p("[write] remember ->", json.dumps(w, ensure_ascii=False))
            p("[write] brain   ->", json.dumps(fw, ensure_ascii=False)[:300])
        except Exception as e:
            p("[write] ERROR", e)

    return results


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    if cmd == "recall":
        print(json.dumps(recall(" ".join(sys.argv[2:]) or "", k=6), ensure_ascii=False, indent=2))
    elif cmd == "remember":
        print(json.dumps(remember(" ".join(sys.argv[2:]) or ""), ensure_ascii=False, indent=2))
    elif cmd == "stats":
        print(json.dumps(stats(), ensure_ascii=False, indent=2))
    else:
        print("=== gama_memory SELF-TEST ===")
        res = _selftest()
        _m = res.get("mock", {})
        ok = (_m.get("unique_ok") and _m.get("dedup_ok")
              and res.get("guards", {}).get("ok"))
        print("=== RESULT:", "PASS" if ok else "CHECK", "===")
        sys.exit(0 if ok else 1)
