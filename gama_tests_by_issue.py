# -*- coding: utf-8 -*-
"""EXPLORE_TESTS_BY_ISSUE_V1 (2026-12-04, mjereno na 17 pytest zadataka: hit@1 7/17, hit@5 10/17).

Problem: `_explore_pack` (gama_harness.py:37478) bira testove preko `locate_api.locate` -> top
moduli su `src/_pytest/fixtures.py` itd., pa za 5413/9359 nijedan test fajl koji testira bug
nije u promptu. Opencode to ne radi - `grep -rn ExceptionInfo testing/`.

Ova funkcija radi isto deterministicki i BEZ modela (~1,4 s po repou):
  - imena iz issue-a (snake_case / camelCase nose vise, `def test_<x>` i ime fajla najvise),
  - preskoci `example_scripts/`, `doc/` (nisu testovi projekta),
  - duzina fajla smanjuje skor.

Upotreba u harnessu (poslije `_repo_locate`, prije `_explore_pack`):
    import gama_tests_by_issue as _tbi
    _t = _tbi.tests_for_issue(proj, text, k=3)       # [(score, relpath), ...]
  i listu ubaciti u prompt: "VIDLJIVI TEST FAJLOVI: ..." (model ih procita/`grep`-uje).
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
    # REPO_ROOT_GUARD_V1 (2026-12-08, STALL_GUARD: os.walk nad /tmp (27k ulaza) je drzao
    # chat 176s+ i zadatak je umro). Nikad ne hodaj po krovnim/temp folderima; i tvrd cap.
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
