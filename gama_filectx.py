#!/usr/bin/env python3
"""P3 FILE-LEVEL CONTEXT BLOCK — signatures + docstring line + callers, per file.

Hypothesis: the localization layer already picks the right *file* ~72% of the
time (hit@5), but the model still edits the wrong *function* inside it
(pytest-5495: edited `_diff_text` instead of `_compare_eq_sequence`). A compact
file map — every def/class with its line and one docstring line, plus up to 3
call sites for the 5 biggest functions — should make the choice explicit at a
fraction of the prefetch cost.

Pure stdlib + ast. Offline. Deterministic (sorted walk, stable sorting keys,
line-boundary truncation).

Library:
    from file_ctx import block
    s = block("/tmp/swebench/pristine/pytest-dev__pytest-5495",
              "src/_pytest/assertion/util.py", max_chars=2500)

CLI:
    python3 file_ctx.py <repo> <path> [--max-chars 2500] [--json]
"""
import argparse
import ast
import json
import os
import re
import sys
import time

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".tox",
             ".eggs", "build", "dist", ".mypy_cache", ".pytest_cache", "_hidden"}
SRC_EXT = ".py"
MAX_CALLER_SCAN = 4000  # safety: stop after N py files


def _first_line(text):
    if not text:
        return ""
    for ln in text.strip().splitlines():
        ln = " ".join(ln.split())
        if ln:
            return ln
    return ""


def _is_test_path(rel):
    return ("/tests/" in "/" + rel or os.path.basename(rel).startswith("test_")
            or os.path.basename(rel).endswith("_test.py"))


def _walk_defs(tree):
    """All def/class nodes, module order, with nesting depth and size in lines."""
    out = []

    def rec(node, depth):
        for ch in getattr(node, "body", []) or []:
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                end = getattr(ch, "end_lineno", ch.lineno) or ch.lineno
                out.append({
                    "name": ch.name,
                    "line": ch.lineno,
                    "end": end,
                    "size": max(1, end - ch.lineno + 1),
                    "kind": "class" if isinstance(ch, ast.ClassDef) else "def",
                    "depth": depth,
                    "doc": _first_line(ast.get_docstring(ch)),
                })
                rec(ch, depth + 1)
    rec(tree, 0)
    return out


def _iter_py(repo):
    n = 0
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for f in sorted(files):
            if f.endswith(SRC_EXT):
                yield os.path.join(root, f)
                n += 1
                if n >= MAX_CALLER_SCAN:
                    return


def _find_callers(repo, names, self_rel, per_fn=3):
    """One pass over the repo; `name(` occurrences, definition lines excluded.

    Ranking: non-test files first, then path, then line. Cap per function.
    """
    if not names:
        return {}
    pat = re.compile(r"\b(%s)\s*\(" % "|".join(re.escape(n) for n in names))
    defpat = re.compile(r"\b(?:def|class)\s+(%s)\b" % "|".join(re.escape(n) for n in names))
    hits = {n: [] for n in names}
    for fp in _iter_py(repo):
        rel = os.path.relpath(fp, repo)
        try:
            with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            if "(" not in line or line.lstrip().startswith("#"):
                continue
            m = pat.search(line)
            if not m or defpat.search(line):
                continue
            name = m.group(1)
            if len(hits[name]) >= per_fn * 3:  # keep a small pool, then rank
                continue
            hits[name].append((_is_test_path(rel), rel, i, line.strip()[:80]))
    out = {}
    for name, rows in hits.items():
        rows.sort(key=lambda r: (r[0], r[1], r[2]))
        out[name] = [{"file": r[1], "line": r[2], "is_test": r[0]} for r in rows[:per_fn]]
    return out


def build(repo, path, max_chars=2500, top_n=5, per_fn=3):
    """Same as block() but returns a dict with metadata (for measurement)."""
    t0 = time.perf_counter()
    rel = path
    fp = path if os.path.isabs(path) else os.path.join(repo, path)
    if not os.path.isfile(fp):
        return {"ok": False, "error": "no such file: %s" % fp, "text": "", "ms": 0.0}
    try:
        with open(fp, "r", encoding="utf-8", errors="replace") as fh:
            src = fh.read()
    except OSError as e:
        return {"ok": False, "error": str(e), "text": "", "ms": 0.0}
    rel = os.path.relpath(fp, repo) if os.path.isabs(fp) else path
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        head = "FILE %s — parse error line %s: %s" % (rel, e.lineno, e.msg)
        return {"ok": True, "text": head[:max_chars], "parse_error": True,
                "chars": min(len(head), max_chars), "ms": 0.0,
                "size_full": len(src), "defs": [], "callers": {}}

    defs = _walk_defs(tree)
    names = [d["name"] for d in defs]
    top = sorted(defs, key=lambda d: (-d["size"], d["line"]))[:top_n]
    callers = _find_callers(repo, [d["name"] for d in top], rel, per_fn=per_fn)

    head = []
    mod_doc = _first_line(ast.get_docstring(tree))
    head.append("FILE %s | %d B, %d def/class%s" % (
        rel, len(src), len(defs), (" | " + mod_doc) if mod_doc else ""))
    head_txt = "\n".join(head) + "\nDEFS:\n"

    def def_line(d, with_doc):
        pad = "  " * d["depth"]
        kind = "class " if d["kind"] == "class" else ""
        doc = (" — " + d["doc"]) if (with_doc and d["doc"]) else ""
        return "%sL%-4d %s%s%s" % (pad, d["line"], kind, d["name"], doc)

    def render_defs(budget, ultra=False):
        """Guarantee every name, then spend leftover budget on docstrings.

        Returns (text, truncated). Densities: full (`L16 def f — doc`),
        compact (`L16 f`), ultra (`f:16, g:22, ...` wrapped) only if needed.
        """
        if ultra:
            toks = ["%s%s:%d" % ("class " if d["kind"] == "class" else "", d["name"], d["line"])
                    for d in defs]
            out, cur = [], ""
            for t in toks:
                if len(cur) + len(t) + 2 > 110:
                    out.append(cur)
                    cur = ""
                cur = (cur + ", " + t) if cur else t
            if cur:
                out.append(cur)
            return "\n".join(out), False
        lines = [def_line(d, True) for d in defs]
        used = sum(len(x) + 1 for x in lines)
        if used > budget:                             # names first
            compact = [def_line(d, False) for d in defs]
            used = sum(len(x) + 1 for x in compact)
            lines = list(compact)
            left = budget - used
            # spend leftover on the biggest functions first (likeliest targets)
            order = sorted(range(len(defs)), key=lambda i: (-defs[i]["size"], defs[i]["line"]))
            for i in order:
                d = defs[i]
                extra = len(def_line(d, True)) - len(compact[i])
                if extra <= left:
                    lines[i] = def_line(d, True)
                    left -= extra
        if used > budget:                             # still over: trim by name
            out, u = [], 0
            for i, ln in enumerate(lines):
                if u + len(ln) + 1 > budget:
                    out.append("... +%d more def/class" % (len(lines) - i))
                    break
                out.append(ln)
                u += len(ln) + 1
            return "\n".join(out), True
        return "\n".join(lines), False

    cl_head = []
    cl_lines = []
    if callers:
        cl_head.append("CALLERS (top %d by size):" % len(top))
        for d in top:
            sites = callers.get(d["name"]) or []
            if sites:
                where = ", ".join("%s:%d%s" % (s["file"], s["line"], " (test)" if s["is_test"] else "")
                                  for s in sites)
                cl_lines.append("  %s <- %s" % (d["name"], where))
            else:
                cl_lines.append("  %s <- (no call site found)" % d["name"])

    def try_render(n, ultra):
        cl_block = ""
        if n and cl_lines:
            cl_block = "\n".join(cl_head + cl_lines[:n]) + "\n"
        budget = max_chars - len(head_txt) - len(cl_block) - 2
        body, trunc = render_defs(budget, ultra=ultra)
        text = head_txt + body
        if cl_block:
            text += "\n" + cl_block.rstrip("\n")
        return text + "\n", trunc

    text = ""
    for ultra in (False, True):
        for n in range(len(cl_lines), -1, -1):
            text, trunc = try_render(n, ultra)
            if len(text) <= max_chars and (not trunc or (ultra and n == 0)):
                break
        else:
            continue
        break
    if len(text) > max_chars:               # pathological: trim on line boundary
        text = text[:max_chars].rsplit("\n", 1)[0] + "\n[... skraceno na %d znakova]" % max_chars
        text = text[:max_chars]
    if len(text) > max_chars:               # still too big: trim on line boundary
        text = text[:max_chars].rsplit("\n", 1)[0] + "\n[... skraceno na %d znakova]" % max_chars
        text = text[:max_chars]

    ms = (time.perf_counter() - t0) * 1000.0
    return {"ok": True, "text": text, "chars": len(text), "ms": round(ms, 2),
            "size_full": len(src), "defs": [d["name"] for d in defs],
            "n_defs": len(defs), "callers": callers, "path": rel}


def block(repo, path, max_chars=2500):
    """Deterministic file-level context block, at most `max_chars` characters."""
    return build(repo, path, max_chars=max_chars)["text"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("path")
    ap.add_argument("--max-chars", type=int, default=2500)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = build(a.repo, a.path, max_chars=a.max_chars)
    if a.json:
        r2 = dict(r)
        r2["callers_n"] = {k: len(v) for k, v in (r.get("callers") or {}).items()}
        r2.pop("callers", None)
        print(json.dumps(r2, indent=1, ensure_ascii=False))
    else:
        sys.stdout.write(r["text"])
    return 0 if r.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
