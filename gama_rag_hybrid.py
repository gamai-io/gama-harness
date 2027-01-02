#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_rag_hybrid - hybrid code search: BM25 + embedding (RRF).

Goal: a single read-only code search tool that combines exact keyword
(BM25, pure Python) and semantic/v3 search via gama_codeindex, then merges
the rankings with Reciprocal Rank Fusion (k=60). Works without an embedding
service (keyword fallback), and without any files (empty list).

API:
  bm25(docs, query, k=10, k1=1.5, b=0.75)
  embed_search(query, k=10, path=None)
  rrf_fuse(rankings, k=60, topk=10)
  search(query, k=10, path=None) -> {ok,results:[{path,line,text,score,src}],
                                     ms,modes,root}

The result is deduplicated by (path, line). Never indexes the whole disk:
scans only `path` (or GAMA_WORKDIR / cwd), with hard limits.
"""

from __future__ import annotations

import math
import os
import re
import time

RRF_K = 60
MAX_FILES = int(os.environ.get("GAMA_RAG_MAX_FILES", "300") or 300)
MAX_TOTAL_LINES = int(os.environ.get("GAMA_RAG_MAX_LINES", "80000") or 80000)
MAX_FILE_BYTES = int(os.environ.get("GAMA_RAG_MAX_FILE_BYTES", "2000000") or 2000000)
MAX_LINE_CHARS = 2000

SKIP_DIRS = {
    "__pycache__", "node_modules", ".git", ".venv", "venv", "dist", "build",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".serena", ".crush", "out",
    "checkpoints", "snapshots", "tmp",
}
TEXT_EXTS = {
    ".py", ".md", ".ts", ".tsx", ".js", ".jsx", ".txt", ".json", ".yml",
    ".yaml", ".toml", ".cfg", ".ini", ".sh", ".css", ".html", ".sql", ".rs",
    ".go", ".java", ".c", ".h", ".cpp", ".hpp",
}

_TOK = re.compile(r"[A-Za-z0-9_]{2,}", re.UNICODE)


def _tok(text):
    """Tokeni za BM25 (mala slova, >=2 znaka)."""
    return _TOK.findall(str(text or "").lower())


def _norm_base(path):
    base = os.path.abspath(str(path or "").strip() or os.environ.get("GAMA_WORKDIR") or os.getcwd())
    if base == os.sep:
        base = os.path.abspath(os.environ.get("GAMA_WORKDIR") or os.getcwd())
    return base


def _norm_doc(item, idx):
    if isinstance(item, dict):
        return {
            "path": str(item.get("path") or item.get("file") or ""),
            "line": int(item.get("line") or 0),
            "text": str(item.get("text") or item.get("snippet") or ""),
        }
    return {"path": "", "line": idx + 1, "text": str(item)}


def bm25(docs, query, k=10, k1=1.5, b=0.75):
    """BM25 ranking. docs = [{path,line,text}] or [str].

    Returns a list of {path,line,text,score,src:"bm25"} in descending score order.
    """
    norm = [_norm_doc(d, i) for i, d in enumerate(docs or [])]
    q = _tok(query)
    if not q or not norm:
        return []
    try:
        k = max(1, int(k))
    except (TypeError, ValueError):
        k = 10

    toks = [_tok(d["text"]) for d in norm]
    n = len(toks)
    avgdl = (sum(len(t) for t in toks) / float(n)) or 1.0
    df = {}
    for t in toks:
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    idf = {}
    for w in set(q):
        nq = df.get(w, 0)
        idf[w] = math.log(1.0 + (n - nq + 0.5) / (nq + 0.5))

    scored = []
    for i, t in enumerate(toks):
        dl = len(t) or 1
        tf = {}
        for w in t:
            tf[w] = tf.get(w, 0) + 1
        s = 0.0
        for w in q:
            f = tf.get(w, 0)
            if not f:
                continue
            s += idf[w] * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / avgdl))
        if s > 0:
            scored.append((s, norm[i]))
    scored.sort(key=lambda x: (-x[0], x[1]["path"], x[1]["line"]))
    return [
        {
            "path": d["path"],
            "line": d["line"],
            "text": d["text"].strip()[:600],
            "score": round(s, 4),
            "src": "bm25",
        }
        for s, d in scored[:k]
    ]


def embed_search(query, k=10, path=None):
    """Semantic search via gama_codeindex (if available).

    Try/except: without a service/index returns [] and search continues keyword-only.
    """
    if not str(query or "").strip():
        return []
    try:
        import gama_codeindex as _ci
    except Exception:
        return []
    try:
        rows = _ci.search(_norm_base(path), str(query), k=max(1, int(k)))
    except Exception:
        return []
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        fp = r.get("file") or r.get("path") or ""
        if not fp:
            continue
        try:
            ln = int(r.get("line") or 0)
        except (TypeError, ValueError):
            ln = 0
        try:
            sc = float(r.get("score") or 0.0)
        except (TypeError, ValueError):
            sc = 0.0
        out.append({
            "path": str(fp),
            "line": ln,
            "text": str(r.get("snippet") or r.get("text") or "").strip()[:600],
            "score": round(sc, 4),
            "src": "embed",
        })
    return out


def rrf_fuse(rankings, k=60, topk=10):
    """Reciprocal Rank Fusion. rankings = {src: [hits]} or [(src, [hits])].

    Returns deduplicated hits {path,line,text,score,src}, src = "+".join
    of the sources in which the hit appeared.
    """
    pairs = rankings.items() if isinstance(rankings, dict) else (rankings or [])
    try:
        k = max(1, int(k))
    except (TypeError, ValueError):
        k = RRF_K
    try:
        topk = max(1, int(topk))
    except (TypeError, ValueError):
        topk = 10
    agg = {}
    for src, rows in pairs:
        for rank, r in enumerate(rows or [], 1):
            if not isinstance(r, dict):
                continue
            key = (str(r.get("path") or ""), int(r.get("line") or 0))
            slot = agg.get(key)
            if slot is None:
                slot = {
                    "path": key[0], "line": key[1],
                    "text": str(r.get("text") or ""), "score": 0.0,
                    "_src": set(),
                }
                agg[key] = slot
            slot["score"] += 1.0 / (k + rank)
            slot["_src"].add(str(src))
            if not slot["text"] and r.get("text"):
                slot["text"] = str(r["text"])
    out = []
    for slot in agg.values():
        out.append({
            "path": slot["path"],
            "line": slot["line"],
            "text": slot["text"].strip()[:600],
            "score": round(slot["score"], 6),
            "src": "+".join(sorted(slot["_src"])),
        })
    out.sort(key=lambda x: (-x["score"], x["path"], x["line"]))
    return out[:topk]


def _iter_docs(base):
    """Generator of candidate lines within base, with hard limits.

    Skips .gitignored files/directories via path_ignore (nested .gitignore and
    `!` negation supported). Never raises on unreadable entries.
    """
    nfiles = 0
    nlines = 0
    try:
        from gama_core.integrations.path_ignore import walk_files
        candidates = walk_files(
            base, exts=TEXT_EXTS, skip_dirs=SKIP_DIRS, max_files=0,
            use_gitignore=True, skip_hidden_dirs=True, skip_hidden_files=False,
        )
    except Exception:
        candidates = []
        try:
            for root, dirs, files in os.walk(base):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
                for fn in sorted(files):
                    if os.path.splitext(fn)[1].lower() in TEXT_EXTS:
                        candidates.append(os.path.join(root, fn))
        except Exception:
            candidates = []
        candidates.sort()
    for fp in candidates:
        if nfiles >= MAX_FILES or nlines >= MAX_TOTAL_LINES:
            return
        try:
            if os.path.getsize(fp) > MAX_FILE_BYTES:
                continue
            with open(fp, encoding="utf-8", errors="replace") as fh:
                nfiles += 1
                for i, line in enumerate(fh, 1):
                    text = line.strip()
                    if not text:
                        continue
                    yield {"path": fp, "line": i, "text": text[:MAX_LINE_CHARS]}
                    nlines += 1
                    if nlines >= MAX_TOTAL_LINES:
                        return
        except OSError:
            continue


def search(query, k=10, path=None):
    """Hybrid search. Returns {ok,results,ms,modes,root}."""
    t0 = time.perf_counter()
    q = str(query or "").strip()
    try:
        k = max(1, min(50, int(k)))
    except (TypeError, ValueError):
        k = 10
    if not q:
        return {"ok": False, "err": "query je obavezan", "results": [], "ms": 0.0, "modes": []}
    base = _norm_base(path)
    try:
        docs = list(_iter_docs(base))
    except Exception as e:
        return {"ok": False, "err": "scan: %s" % str(e)[:200], "results": [], "ms": 0.0, "modes": []}

    fetch = max(k * 4, 20)
    b_hits = bm25(docs, q, k=fetch)
    e_hits = embed_search(q, fetch, base)
    modes = []
    if b_hits:
        modes.append("bm25")
    if e_hits:
        modes.append("embed")

    if b_hits and e_hits:
        res = rrf_fuse({"bm25": b_hits, "embed": e_hits}, k=RRF_K, topk=fetch)
    elif b_hits:
        res = b_hits
    else:
        res = e_hits

    seen = set()
    out = []
    for r in res:
        key = (r.get("path"), r.get("line"))
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
        if len(out) >= k:
            break
    return {
        "ok": True,
        "results": out,
        "ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "modes": modes,
        "root": base,
    }


def auto_context(query, path=None, k=5, max_chars=4000):
    """Compact context string from search(): `path:line: snippet` lines capped
    at max_chars. Fail-open: returns ok=False on any error, never recurses."""
    empty = {"ok": False, "text": "", "results": [], "modes": [], "root": ""}
    try:
        try:
            k = max(1, min(50, int(k)))
        except (TypeError, ValueError):
            k = 5
        try:
            max_chars = max(0, int(max_chars))
        except (TypeError, ValueError):
            max_chars = 4000
        res = search(query, k=k, path=path)
        if not isinstance(res, dict) or not res.get("ok"):
            if isinstance(res, dict):
                empty["modes"] = list(res.get("modes") or [])
                empty["root"] = str(res.get("root") or "")
            return empty
        results = res.get("results") or []
        lines = []
        total = 0
        for r in results:
            if not isinstance(r, dict):
                continue
            p = str(r.get("path") or "")
            ln = r.get("line")
            try:
                ln = int(ln or 0)
            except (TypeError, ValueError):
                ln = 0
            snippet = " ".join(str(r.get("text") or "").split())
            entry = "%s:%d: %s" % (p, ln, snippet)
            if max_chars <= 0:
                break
            sep = 1 if lines else 0
            remaining = max_chars - total - sep
            if remaining <= 0:
                break
            if len(entry) > remaining:
                entry = entry[:remaining]
            if not entry:
                break
            lines.append(entry)
            total += len(entry) + sep
            if total >= max_chars:
                break
        return {
            "ok": True,
            "text": "\n".join(lines),
            "results": results,
            "modes": list(res.get("modes") or []),
            "root": str(res.get("root") or ""),
        }
    except Exception as e:
        out = dict(empty)
        out["err"] = "%s: %s" % (type(e).__name__, str(e)[:200])
        return out


if __name__ == "__main__":
    import json
    import sys

    _q = sys.argv[1] if len(sys.argv) > 1 else ""
    _p = sys.argv[2] if len(sys.argv) > 2 else None
    print(json.dumps(search(_q, path=_p), ensure_ascii=False, indent=2))
