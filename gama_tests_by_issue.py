# -*- coding: utf-8 -*-
"""EXPLORE_TESTS_BY_ISSUE_V1 (2026-12-04, measured on 17 pytest tasks: hit@1 7/17, hit@5 10/17).

Problem: `_explore_pack` (gama_harness.py:37478) selects tests via `locate_api.locate` -> top
modules are `src/_pytest/fixtures.py` etc., so for 5413/9359 no test file that tests the bug
is in the prompt. Opencode doesn't do this - `grep -rn ExceptionInfo testing/`.

This function does the same deterministically and WITHOUT a model (~1.4 s per repo):
  - names from the issue (snake_case / camelCase carry more, `def test_<x>` and file name carry the most),
  - skip `example_scripts/`, `doc/` (not project tests),
  - file length lowers the score.

Usage in harness (after `_repo_locate`, before `_explore_pack`):
    import gama_tests_by_issue as _tbi
    _t = _tbi.tests_for_issue(proj, text, k=3)       # [(score, relpath), ...]
  and insert the list into the prompt: "VISIBLE TEST FILES: ..." (the model reads/`grep`s them).
"""
import os
import re

STOP = {"testdir", "pytest", "assert", "line", "code", "file", "result", "should",
        "would", "which", "there", "that", "this", "with", "from", "have", "been",
        "when", "prints", "print", "python", "error", "fails", "failed", "expected",
        "using", "used", "value", "returns", "return", "raise", "raises", "except",
        "tests", "test", "issue", "describe", "description"}


def issue_core(issue, limit=6000):
    """Skini pip list / traceback / dugacke blokove."""
    s = str(issue or "")
    s = re.split(r"(?im)^\s*(pip list|Package\s+Version|python -m pip freeze)", s)[0]
    s = re.split(r"(?im)^-----+\s*$", s)[0]
    return s[:limit].strip()


def tests_for_issue(repo, issue, k=3, max_files=4000):
    ic = issue_core(issue)
    if not ic or not repo or not os.path.isdir(repo):
        return []
    low_ic = ic.lower()
    words = {w.lower() for w in re.findall(r"[A-Za-z_]{3,}", ic)}
    camel = set(re.findall(r"\b[a-z][a-zA-Z0-9]*(?:[A-Z][a-zA-Z0-9]*){1,}\b", ic))
    names = sorted({n for n in words if n not in STOP} | {c.lower() for c in camel})
    cands, seen = [], 0
    # REPO_ROOT_GUARD_V1 (2026-12-08, STALL_GUARD: os.walk over /tmp (27k entries) kept the
    # chat alive for 176s+ and the task died). Never walk top-level/temp folders; and a hard cap.
    _rp = os.path.abspath(str(repo)).rstrip("/")
    if _rp in ("/", "/tmp", "/root", "/opt", "/home", os.path.expanduser("~")):
        return []
    _walk_t0 = __import__("time").time()
    for root, dirs, files in os.walk(repo):
        if __import__("time").time() - _walk_t0 > 8.0:
            break
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules", ".gama", "venv", ".venv", "site-packages")]
        if any(x in root for x in ("/.git", "__pycache__", ".gama", "node_modules")):
            continue
        if "example_scripts" in root or "%sdoc%s" % (os.sep, os.sep) in root + os.sep:
            continue
        for f in files:
            if not (f.startswith("test_") and f.endswith(".py")):
                continue
            seen += 1
            if seen > max_files:
                break
            rel = os.path.relpath(os.path.join(root, f), repo)
            try:
                low = open(os.path.join(root, f), encoding="utf-8", errors="replace").read().lower()
            except OSError:
                continue
            stem = f[:-3].lower()
            score = 0
            for n in names:
                if n not in low:
                    continue
                w = 4 if len(n) >= 8 else 3 if len(n) >= 6 else 1
                if re.search(r"def %s\b" % re.escape(n), low) or \
                        re.search(r"class %s\b" % re.escape(n), low):
                    w += 6
                if re.search(r"def test_%s_" % re.escape(n), low):
                    w += 6
                parts = re.findall(r"[a-z][a-z0-9]+", n)
                if len(parts) >= 2 and all(x in stem for x in parts if len(x) > 2):
                    w += 8
                if len(n) >= 5 and stem.endswith(n):
                    w += 10
                elif len(n) >= 7 and n in stem:
                    w += 6
                if ((n.endswith("info") or n.endswith("source")) and n[:1] in stem):
                    w += 8
                score += w
            if score >= 12:
                cands.append((score - 0.15 * len(low) / 1000.0, rel))
    cands.sort(reverse=True)
    return [(round(s, 1), r) for s, r in cands[:k]]
