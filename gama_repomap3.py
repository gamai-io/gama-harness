#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_repomap3.py — REPO-MAP v3: AST graf + tezinski PageRank + token budzet.

Cilj: bolji izbor fajlova i simbola za kontekst (Aider PageRank ideja), bez
vanjskih zavisnosti i bez diranja gama_harness.py / ui.

Graf (svi cvorovi su fajlovi):
  - fajl -> fajl preko importa (tezina = broj importa),
  - fajl -> fajl preko poziva simbola (tezina = 1 + log1p(broj poziva)).
PageRank: alpha=0.85, tacno 20 iteracija, personalizacija =
  1 + svjezina izmjene (recent edit) + poklapanje s upitom.

Token budzet: ~4 znaka = 1 token; fajlovi se popunjavaju po ranku dok ukupno
ne bi preslo budzet (default 4000). Output je JSON:
  {ok, root, query, budget_tokens, total_tokens, files:[{path,rank,tokens,symbols}], ms}

Upotreba:
  python3 gama_repomap3.py --root /opt/gama-harness --query "kako radi agent loop"
  python3 gama_repomap3.py --root . --json --budget 4000 --max-files 200
"""
from __future__ import annotations

import argparse
import ast
import json
import math
import os
import threading
import re
import sys
import time
from collections import Counter, defaultdict

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "dist", "build", "out", "target",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox",
    ".venv", "venv", "env", ".idea", ".gradle", "vendor", "site-packages",
    ".next", ".nuxt", "coverage", "lsp", "rustup", "toolchains", "goroot",
    ".cargo", ".serena", ".crush", "checkpoints", "lib",
}
MAX_FILE_BYTES = 20 * 1024 * 1024
DEFAULT_BUDGET = 4000
CHARS_PER_TOKEN = 4
PAGERANK_ALPHA = 0.85
PAGERANK_ITERS = 20
RECENT_DAYS = 7.0
KIND_WEIGHT = {"def": 1.0, "class": 1.15, "method": 1.0, "import": 0.1}

STOP_NAMES = {
    "get", "set", "add", "put", "run", "start", "stop", "open", "close", "read",
    "write", "send", "recv", "load", "dump", "dumps", "loads", "copy", "clear",
    "update", "pop", "push", "insert", "remove", "append", "extend", "keys",
    "values", "items", "split", "join", "strip", "format", "encode", "decode",
    "main", "init", "setup", "teardown", "test", "render", "handle", "process",
    "execute", "call", "apply", "parse", "build", "create", "delete", "list",
    "find", "search", "filter", "map", "reduce", "sort", "next", "index",
}


# ---------------------------------------------------------------------------
# discovery
# ---------------------------------------------------------------------------
def iter_py_files(root: str, max_files: int | None = None, max_depth: int | None = None):
    """Deterministicki yield (full, rel, size, mtime) za .py fajlove."""
    root = os.path.abspath(root)
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            if not fn.endswith(".py") or fn.startswith(".#"):
                continue
            full = os.path.join(dirpath, fn)
            try:
                st = os.stat(full)
            except OSError:
                continue
            if st.st_size == 0 or st.st_size > MAX_FILE_BYTES:
                continue
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if max_depth is not None and rel.count("/") > max_depth:
                continue
            found.append((full, rel, st.st_size, st.st_mtime))
    found.sort(key=lambda x: x[1])
    if max_files and len(found) > max_files:
        recent = sorted(found, key=lambda x: (-x[3], x[1]))[:max_files]
        found = sorted(recent, key=lambda x: x[1])
    yield from found


# ---------------------------------------------------------------------------
# AST parse: simboli, importi, pozivi
# ---------------------------------------------------------------------------
def _sig_from_lines(node: ast.AST, lines) -> str:
    ln = getattr(node, "lineno", 0)
    if 1 <= ln <= len(lines):
        return lines[ln - 1].strip()[:160]
    return getattr(node, "name", "")


MAX_AST_BYTES = int(os.environ.get("GAMA_REPOMAP3_MAX_AST_BYTES", "600000"))
PY_DEF_RE = re.compile(r"^(\s*)(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(")
PY_CLASS_RE = re.compile(r"^(\s*)class\s+([A-Za-z_]\w*)\s*[:(]")
PY_IMPORT_RE = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))")
CALL_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\(")


STMT_CONTAINERS = (ast.Module, ast.If, ast.Try, ast.With, ast.AsyncWith,
                   ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler)
CALL_RE = re.compile(r"(?<!def )(?<!class )\b([A-Za-z_]\w*)\s*\(")
CALL_SKIP = frozenset({
    "if", "for", "while", "return", "def", "class", "elif", "with", "except",
    "print", "len", "str", "int", "float", "bool", "list", "dict", "set",
    "tuple", "range", "isinstance", "issubclass", "open", "super", "type",
    "getattr", "setattr", "hasattr", "enumerate", "zip", "sorted", "any", "all",
    "min", "max", "sum", "abs", "round", "repr", "compile", "exec", "eval",
})


def parse_file(text: str) -> dict:
    """AST za simbole/importe (samo statement nivo) + regex za pozive."""
    out = {"symbols": [], "imports": [], "calls": [], "error": None, "backend": "ast"}
    try:
        tree = ast.parse(text)
    except Exception as e:  # SyntaxError i sl.
        out["error"] = f"{type(e).__name__}: {e}"
        return out

    symbols = out["symbols"]
    imports = out["imports"]
    lines = text.splitlines()

    def walk(node, chain):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.Import, ast.ImportFrom)):
                _collect_import(ch, imports)
            elif isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = ch.name
                kind = "class" if isinstance(ch, ast.ClassDef) else "def"
                qname = ".".join((*chain, name))
                symbols.append({"name": name, "qname": qname, "kind": kind,
                                "line": getattr(ch, "lineno", 0),
                                "sig": _sig_from_lines(ch, lines)})
                walk(ch, (*chain, name))
            elif isinstance(ch, STMT_CONTAINERS):
                walk(ch, chain)

    walk(tree, ())
    for cm in CALL_RE.finditer(text):
        tok = cm.group(1)
        if tok not in CALL_SKIP:
            out["calls"].append(tok)
    return out


def parse_fast(text: str) -> dict:
    """Regex fallback za velike .py fajlove (> MAX_AST_BYTES); priblizni graf."""
    out = {"symbols": [], "imports": [], "calls": [], "error": None, "backend": "regex"}
    lines = text.splitlines()
    stack = []  # (indent, qname)
    for i, line in enumerate(lines, 1):
        if len(line) > 2000:
            continue
        m = PY_IMPORT_RE.match(line)
        if m:
            if m.group(1):
                out["imports"].append(m.group(1))
            else:
                for part in m.group(2).split(","):
                    mod = part.strip().split(" as ")[0].strip()
                    if mod:
                        out["imports"].append(mod)
            continue
        m = PY_DEF_RE.match(line) or PY_CLASS_RE.match(line)
        if m:
            indent = len(m.group(1).expandtabs(8))
            while stack and stack[-1][0] >= indent:
                stack.pop()
            name = m.group(2)
            qname = ".".join([p[1] for p in stack] + [name])
            kind = "class" if m.re is PY_CLASS_RE else "def"
            out["symbols"].append({"name": name, "qname": qname, "kind": kind,
                                   "line": i, "sig": line.strip()[:160]})
            stack.append((indent, name))
            continue
        for cm in CALL_RE.finditer(line):
            tok = cm.group(1)
            if tok not in ("if", "for", "while", "return", "def", "class", "elif",
                           "with", "except", "print", "len", "str", "int", "list",
                           "dict", "set", "tuple", "range", "isinstance", "open"):
                out["calls"].append(tok)
    return out


def _collect_import(node, imports):
    if isinstance(node, ast.Import):
        for a in node.names:
            imports.append(a.name)
    else:  # ImportFrom
        mod = node.module or ""
        if node.level:
            mod = ("." * node.level) + mod
        if mod:
            imports.append(mod)
        for a in node.names:
            if a.name and a.name != "*":
                imports.append((mod + "." + a.name) if mod else a.name)


# ---------------------------------------------------------------------------
# module resolution: dotted import -> repo fajl
# ---------------------------------------------------------------------------
def _module_keys(rel: str) -> set[str]:
    base = rel[:-3] if rel.endswith(".py") else rel
    parts = base.split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    keys = set()
    for i in range(len(parts)):
        keys.add(".".join(parts[i:]))
    if parts:
        keys.add(parts[-1])
    return keys


def build_module_index(paths) -> dict[str, set[str]]:
    idx = defaultdict(set)
    for rel in paths:
        for k in _module_keys(rel):
            idx[k].add(rel)
    return idx


def resolve_import(mod: str, src_rel: str, index) -> set[str]:
    mod = mod.replace("/", ".").strip(".")
    if not mod:
        return set()
    cands = set()
    if mod in index:
        cands |= index[mod]
    last = mod.split(".")[-1]
    if last != mod and last in index:
        cands |= index[last]
    cands.discard(src_rel)
    return {p for p in cands if p != src_rel}


# ---------------------------------------------------------------------------
# graf + PageRank
# ---------------------------------------------------------------------------
def build_graph(parsed: dict, index) -> dict:
    """parsed: rel -> parse_file rezultat.

    Vrati {edges, imports_n, refs_n, defs}. Tezine poziva su dampovane:
    rijetki i specificni simboli nose vise od generickih (flush/strip/get).
    """
    defs = defaultdict(set)
    for rel, p in parsed.items():
        for s in p["symbols"]:
            defs[s["name"]].add(rel)

    calls_global = Counter()
    per_file_calls = {}
    refs_n = Counter()
    for rel, p in parsed.items():
        c = Counter()
        for callee in p["calls"]:
            refs_n[callee] += 1
            if len(callee) < 4 or callee in STOP_NAMES:
                continue
            c[callee] += 1
            calls_global[callee] += 1
        per_file_calls[rel] = c

    edges = defaultdict(lambda: defaultdict(float))
    imports_n = Counter()
    for rel in sorted(parsed):
        for mod in parsed[rel]["imports"]:
            for dst in resolve_import(mod, rel, index):
                edges[rel][dst] += 1.0
                imports_n[rel] += 1
        for callee, cnt in per_file_calls[rel].items():
            _dl = defs.get(callee)
            if not _dl:
                continue
            # BUILDMAP_HANG_V1 (2026-12-06, HANG_DUMP: gama_repomap3.py:282 visio 312 s u
            # build_graph -> context compression -> benchmark dobio steps=0).
            # Uzrok: ime koje definise mnogo fajlova (npr. `__init__`, `run`, `main`) pravi
            # defs[callee] sa hiljadama clanova, a lista se pravi iznova za SVAKI fajl x SVAKI
            # callee -> O(F x C x D). Cap po callee-u zadrzava signifikantne grane.
            _cap = 40
            if len(_dl) > _cap:
                _dl = list(_dl)[:_cap]
            dsts = [d for d in _dl if d != rel]
            if not dsts:
                continue
            df = len(_dl)
            idf = 1.0 / (1.0 + math.log1p(df))
            damp = 1.0 / (1.0 + math.log1p(calls_global[callee]))
            w = (1.0 + math.log1p(cnt)) * idf * damp
            for dst in dsts:
                edges[rel][dst] += w
    return {"edges": edges, "imports_n": imports_n, "refs_n": refs_n, "defs": defs}


def pagerank(nodes, edges, personal, alpha=PAGERANK_ALPHA, iters=PAGERANK_ITERS):
    """Tezinski PageRank sa dangling distribucijom; tacno `iters` iteracija."""
    n = len(nodes)
    if n == 0:
        return {}
    idx = {f: i for i, f in enumerate(nodes)}
    out_w = [0.0] * n
    incoming = [[] for _ in range(n)]
    for src, dsts in edges.items():
        i = idx.get(src)
        if i is None:
            continue
        for dst, w in dsts.items():
            j = idx.get(dst)
            if j is None or i == j:
                continue
            w = max(0.05, float(w))
            out_w[i] += w
            incoming[j].append((i, w))
    psum = sum(personal.values()) or 1.0
    p = [personal.get(f, 1.0) / psum for f in nodes]
    rank = p[:]
    for _ in range(iters):
        new = [0.0] * n
        dangling = sum(rank[i] for i in range(n) if out_w[i] == 0.0)
        for i in range(n):
            new[i] = (1.0 - alpha) * p[i] + alpha * dangling * p[i]
        for j in range(n):
            acc = 0.0
            for i, w in incoming[j]:
                acc += rank[i] * (w / out_w[i])
            new[j] += alpha * acc
        rank = new
    return dict(zip(nodes, rank, strict=False))


# ---------------------------------------------------------------------------
# query / recent / symbol scoring
# ---------------------------------------------------------------------------
QUERY_STOP = {
    "kako", "radi", "sta", "šta", "koji", "koja", "koje", "gdje", "zasto",
    "zašto", "the", "how", "does", "work", "works", "and", "for", "with",
    "what", "where", "why", "from", "into", "this", "that", "code",
}


def norm_query(q: str):
    return [t for t in re.findall(r"[A-Za-z0-9_]+", (q or "").lower())
            if len(t) >= 2 and t not in QUERY_STOP]


def query_text_score(text: str, terms) -> float:
    low = text.lower()
    return sum(1.0 for t in terms if t in low)


def recent_score(mtime: float, now: float) -> float:
    age_days = max(0.0, (now - mtime) / 86400.0)
    return 1.0 / (1.0 + age_days / RECENT_DAYS)


def sym_match(sym, terms) -> float:
    if not terms:
        return 0.0
    name = sym["name"].lower()
    qname = sym["qname"].lower()
    score = 0.0
    for t in terms:
        if t == name:
            score += 3.0
        elif name.startswith(t) or t in name:
            score += 1.6
        elif t in qname:
            score += 0.8
    return score


# ---------------------------------------------------------------------------
# core
# ---------------------------------------------------------------------------
def est_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


def _parse_one(item):
    """Worker za paralelno parsiranje: (full, rel, size, mtime) -> tuple."""
    full, rel, size, mtime = item
    try:
        with open(full, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    parsed = parse_fast(text) if size > MAX_AST_BYTES else parse_file(text)
    return (rel, parsed, size, mtime)


def _load_parsed(items):
    """Parsiraj fajlove; paralelno (fork) kad ih je dovoljno, inace serijski."""
    items = list(items)
    workers = int(os.environ.get("GAMA_REPOMAP3_WORKERS", "0") or 0)
    if workers <= 0:
        workers = min(4, os.cpu_count() or 1)
    results = None
    # REPOMAP_NO_FORK_IN_THREAD_V1 (2026-12-06, HANG_DUMP: extract_compressed_context ->
    # build_map -> _load_parsed -> ProcessPoolExecutor(shutdown) visio 312 s u HTTP handleru,
    # bench dobio steps=0). Uzrok: fork() iz MULTITHREADED daemon procesa (harness ima ~30
    # treadova + HTTP server) naslijedi zauzete lockove -> dijete nikad ne zavrsi -> shutdown
    # ceka do timeout-a. Isti kod sam u skripti: 0.7 s. Pravilo: NIKAD fork iz threada osim
    # ako je proces jednokrvan ILI je izricito dozvoljeno.
    _fork_ok = False
    try:
        _fork_ok = (threading.active_count() <= 2) and str(os.environ.get("GAMA_REPOMAP_FORK", "0")).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        _fork_ok = False
    if _fork_ok and workers > 1 and len(items) >= 64:
        try:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=workers) as ex:
                results = [r for r in ex.map(_parse_one, items, chunksize=8) if r]
        except Exception:
            results = None
    if results is None:
        results = [r for r in (_parse_one(it) for it in items) if r]
    return sorted(results, key=lambda x: x[0])


def build_map(root: str, query: str = "", budget: int = DEFAULT_BUDGET,
              max_files: int | None = None, max_symbols_per_file: int = 8,
              max_depth: int | None = None) -> dict:
    t0 = time.time()
    root = os.path.abspath(root)
    terms = norm_query(query)
    now = time.time()

    parsed, sizes, mtimes = {}, {}, {}
    # REPOMAP_FILE_CAP_V1 (2026-12-07, dokaz: 40 koraka x 25s timeout = 319s po zadatku;
    # repo mapa je ORIJENTACIJA, ne inventar -- parse 600 pytest fajlova nije potreban).
    _mf = max_files
    try:
        if _mf is None:
            _mf = int(os.environ.get("GAMA_REPOMAP_MAX_FILES", "220") or 220)
    except Exception:
        _mf = 220
    for rel, p, size, mtime in _load_parsed(iter_py_files(root, _mf, max_depth)):
        parsed[rel] = p
        sizes[rel] = size
        mtimes[rel] = mtime

    nodes = sorted(parsed)
    if not nodes:
        return {"ok": False, "err": f"nema .py fajlova u: {root}", "root": root,
                "query": query, "budget_tokens": budget, "total_tokens": 0,
                "files": [], "ms": int((time.time() - t0) * 1000)}

    index = build_module_index(nodes)
    graph = build_graph(parsed, index)
    edges = graph["edges"]
    refs_n = graph["refs_n"]

    personal = {}
    for rel in nodes:
        p = 1.0 + recent_score(mtimes.get(rel, 0.0), now)
        if terms:
            path_hits = query_text_score(rel, terms)
            sym_hits = sum(1 for s in parsed[rel]["symbols"] if sym_match(s, terms) > 0)
            if path_hits:
                p += 3.0 * path_hits
            if sym_hits:
                p += min(12.0, 3.0 * math.log1p(sym_hits))
        personal[rel] = p

    ranks = pagerank(nodes, edges, personal)
    max_rank = max(ranks.values()) or 1.0
    base_norm = {f: r / max_rank for f, r in ranks.items()}

    # query rerank: PageRank ostaje struktura, upit mnozi relevantne fajlove
    if terms:
        sym_hits = {}
        path_hits = {}
        for rel in nodes:
            sym_hits[rel] = sum(1 for s in parsed[rel]["symbols"] if sym_match(s, terms) > 0)
            path_hits[rel] = query_text_score(rel, terms)
        max_sym = max(sym_hits.values()) or 1
        qscore = {f: 0.6 * (sym_hits[f] / max_sym) + 0.4 * min(1.0, path_hits[f])
                  for f in nodes}
    else:
        qscore = {f: 0.0 for f in nodes}
    # aditivni blend: struktura (PageRank) + relevantnost upita;
    # testovi/bench/eval su korisni ali rjede glavni odgovor na "kako radi"
    def _prio(rel):
        low = "/" + rel.lower()
        if any(p in low for p in ("/tests/", "/test/", "/bench", "/eval",
                                  "/examples/", "/samples/")):
            return 0.6
        return 1.0

    final = {f: _prio(f) * (0.5 * base_norm[f] + qscore[f]) for f in nodes}
    max_final = max(final.values()) or 1.0
    rank_norm = {f: round(final[f] / max_final, 6) for f in nodes}

    # simboli po fajlu, rangirani
    sym_by_file = {}
    for rel in nodes:
        ranked = []
        for s in parsed[rel]["symbols"]:
            m = sym_match(s, terms)
            refs = refs_n.get(s["name"], 0)
            kw = KIND_WEIGHT.get(s["kind"], 1.0)
            stop_pen = 0.05 if (m == 0.0 and s["name"] in STOP_NAMES) else 1.0
            score = kw * (1.0 + 3.0 * m) * (1.0 + math.log1p(refs)) * stop_pen
            score *= 0.5 + 2.0 * rank_norm.get(rel, 0.0)
            ranked.append({**s, "refs": refs, "score": round(score, 4)})
        ranked.sort(key=lambda x: (-x["score"], x["line"], x["name"]))
        sym_by_file[rel] = ranked

    file_best = {rel: (sym_by_file[rel][0]["score"] if sym_by_file[rel] else 0.0)
                 for rel in nodes}
    order = sorted(nodes, key=lambda f: (-rank_norm[f], -file_best[f], f))

    # --- token budzet ---
    files_out = []
    total_tokens = 0
    for rel in order:
        syms_all = sym_by_file[rel][:max_symbols_per_file]
        # kandidat linije: fajl + simboli (dok ne pređe budzet)
        chosen = []
        head = f"{rel}"
        tokens = est_tokens(head)
        if total_tokens + tokens > budget:
            break
        for s in syms_all:
            line = f"  {s['kind']} {s['qname']} L{s['line']} refs={s['refs']}"
            add = est_tokens(line + "\n")
            if total_tokens + tokens + add > budget:
                break
            chosen.append(s)
            tokens += add
        total_tokens += tokens
        files_out.append({
            "path": rel,
            "rank": rank_norm[rel],
            "tokens": tokens,
            "symbols": [{"name": s["qname"], "kind": s["kind"],
                         "line": s["line"], "score": s["score"]} for s in chosen],
            "mtime": int(mtimes.get(rel, 0)),
            "bytes": sizes.get(rel, 0),
        })

    return {
        "ok": True,
        "root": root,
        "query": query,
        "budget_tokens": budget,
        "total_tokens": total_tokens,
        "files": files_out,
        "files_scanned": len(nodes),
        "symbols_total": sum(len(v) for v in parsed.values()),
        "graph": {"nodes": len(nodes), "edges": sum(len(v) for v in edges.values())},
        "ms": int((time.time() - t0) * 1000),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="REPO-MAP v3 (AST + PageRank + token budget)")
    ap.add_argument("--root", default=".")
    ap.add_argument("--query", default="")
    ap.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    ap.add_argument("--max-files", type=int, default=None)
    ap.add_argument("--max-depth", type=int, default=None)
    ap.add_argument("--max-symbols-per-file", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.root):
        sys.stderr.write(f"root nije direktorij: {args.root}\n")
        return 2
    res = build_map(args.root, args.query, args.budget, args.max_files,
                    args.max_symbols_per_file, args.max_depth)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        for f in res.get("files", []):
            print(f"{f['path']}  rank={f['rank']:.4f} ~{f['tokens']} tok")
            for s in f["symbols"]:
                print(f"  {s['kind']} {s['name']} L{s['line']}")
        print(f"\n-- {res.get('files_scanned', 0)} files, {res.get('total_tokens', 0)}/"
              f"{res['budget_tokens']} tokens, {res.get('ms', 0)} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
