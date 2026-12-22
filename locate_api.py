#!/usr/bin/env python3
"""LOCATE_API — reference implementation of the recommended heuristic (M2+M3).

Pure stdlib, offline, no LLM. The point of this file is that the harness patch is
a ~20 line change: import this, call `locate()`, put the returned block into the
system prompt.

Usage (CLI):
    python3 locate_api.py <repo_dir> <issue.txt> [--limit 8] [--json]

Usage (library):
    from locate_api import locate
    r = locate("/tmp/swebench/pristine/pytest-dev__pytest-5227", issue_text)
    for c in r["candidates"]:
        print(c["file"], c["line"], c["symbol"], c["score"])
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from loc_eval import RepoIndex, build_index, issue_signals, m2_rank, m3_rank, is_test_path, subwords


CACHE_DIR = os.environ.get("GAMA_REPO_INDEX_CACHE", "/var/cache/gama/repo_index")


def locate(proj, issue_text, limit=8, diversify=True, max_files=8000, cache_dir=CACHE_DIR):
    """Rank repo files for an issue. Returns dict with candidates + timings.

    Cost: one full scan of the repo's .py files (no cache). Measured on the
    SWE-bench-Lite sample: ~30-70 ms per task (see REPORT.md).
    """
    t0 = time.perf_counter()
    if not proj or not os.path.isdir(proj):
        return {"ok": False, "error": "no such dir: %r" % proj, "candidates": []}
    idx, cache_state = build_index(proj, cache_dir)
    if idx.n > max_files:                       # safety valve for huge trees
        return {"ok": False, "error": "too many files: %d" % idx.n, "candidates": []}
    t_index = time.perf_counter() - t0

    sig = issue_signals(issue_text)
    t1 = time.perf_counter()
    ranked = m2_rank(idx, sig["syms"], sig["paths"], sig["flags"])
    t_score = time.perf_counter() - t1
    top = ranked[:limit]
    if diversify and len(top) < limit:
        extra = [r for r, _ in m3_rank(idx, sig["syms"], issue_text) if r not in dict(top)]
        top += [(r, 0.0) for r in extra[:limit - len(top)]]

    out = []
    for rel, score in top:
        f = idx.files[rel]
        # best symbol: issue symbol this file defines, else the definition whose
        # name shares most sub-words with the issue symbols (gives a real line)
        best, bestw, bline = None, -1.0, None
        qwords = set()
        for name, w in sig["syms"].items():
            qwords |= set(subwords(name))
            if name in f["defs"]:
                score_sym = 10.0 + w
                if score_sym > bestw:
                    best, bestw, bline = name, score_sym, f["lines"].get(name)
        if best is None:
            for name in f["defs"]:
                ov = len(qwords & set(subwords(name)))
                if ov and ov > bestw:
                    best, bestw, bline = name, float(ov), f["lines"].get(name)
        out.append({"file": rel, "line": bline, "symbol": best,
                    "score": round(score, 4),
                    "size": f["size"],
                    "is_test": is_test_path(rel)})
    return {"ok": True, "candidates": out, "files_indexed": idx.n, "index_cache": cache_state,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
            "index_ms": round(t_index * 1000, 1),
            "score_ms": round(t_score * 1000, 1),
            "symbols": sorted(sig["syms"], key=lambda k: -sig["syms"][k])[:8],
            "flags": sig["flags"]}


def format_block(res, limit=8, max_chars=2200):
    """Prompt block in the same shape the harness already uses."""
    if not res.get("ok"):
        return ""
    lines = ["LOKACIJE IZ ISSUEA (deterministicki; hit@1=50%, hit@5=72% na SWE-bench-Lite; provjeri prije izmjene):"]
    for i, c in enumerate(res["candidates"][:limit], 1):
        loc = c["file"] + ((":%d" % c["line"]) if c["line"] else "")
        extra = []
        if c["symbol"]:
            extra.append("def %s" % c["symbol"])
        if c["is_test"]:
            extra.append("test")
        lines.append("%d. %s%s" % (i, loc, ("  [%s]" % ", ".join(extra)) if extra else ""))
    return ("\n".join(lines))[:max_chars]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("issue", nargs="?", default="-")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    text = sys.stdin.read() if a.issue == "-" else open(a.issue, encoding="utf-8", errors="replace").read()
    res = locate(a.repo, text, limit=a.limit)
    if a.json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
    else:
        print(format_block(res, a.limit))


if __name__ == "__main__":
    main()
