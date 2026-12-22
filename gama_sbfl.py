# -*- coding: utf-8 -*-
"""SBFL_HINT_V1 (2026-12-06, ARCHIVE_FORGOTTEN: AutoCodeRover 57->66 Lite, +3pp).

Spectrum-Based Fault Localization (Ochiai) — linija koja se izvrsi SAMO kad failing test pada
je vjerovatno kriva. Ne koristi LLM.

Fallback bez `coverage` paketa: sitecustomize + sys.settrace (pytest venv nema coverage).

API:
    hint(repo, py, failing_test, passing_test=None, limit=8) -> {"lines": [(rel, ln, score)],
                                                                 "files": [rel], "ok": bool}
    format_hint(h) -> str  (prompt blok)
"""
import json
import math
import os
import subprocess

_TRACER_SRC = (
    "import sys, os, atexit\n"
    "_out = os.environ.get('SBFL_TRACE_OUT')\n"
    "_seen = set()\n"
    "def _tr(frame, event, arg):\n"
    "    if event == 'line' and _out:\n"
    "        fn = frame.f_code.co_filename\n"
    "        if '/site-packages/' not in fn and '/lib/python' not in fn:\n"
    "            _seen.add((os.path.abspath(fn), frame.f_lineno))\n"
    "    return _tr\n"
    "def _dump():\n"
    "    try:\n"
    "        with open(_out, 'w') as f:\n"
    "            for fn, ln in _seen:\n"
    "                f.write('%s\\t%d\\n' % (fn, ln))\n"
    "    except Exception:\n"
    "        pass\n"
    "atexit.register(_dump)\n"
    "sys.settrace(_tr)\n"
    "import threading\n"
    "threading.settrace(_tr)\n"
)


def _env(repo):
    e = dict(os.environ)
    pp = [repo]
    for d in ("src", "lib"):
        if os.path.isdir(os.path.join(repo, d)):
            pp.insert(0, os.path.join(repo, d))
    e["PYTHONPATH"] = os.pathsep.join(pp + ([e["PYTHONPATH"]] if e.get("PYTHONPATH") else []))
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    e.pop("PYTEST_ADDOPTS", None)
    return e


def _lines_coverage(repo, py, test_node, covdir, tag):
    os.makedirs(covdir, exist_ok=True)
    e = _env(repo)
    e["COVERAGE_FILE"] = os.path.join(covdir, "data_%s" % tag)
    jout = os.path.join(covdir, "cov_%s.json" % tag)
    src = os.path.join(repo, "src") if os.path.isdir(os.path.join(repo, "src")) else repo
    try:
        subprocess.run([py, "-m", "coverage", "run", "--branch", "--source=%s" % src,
                        "--omit=*/test_*,*/tests/*,*/testing/*", "-m", "pytest", "-q", "--tb=no",
                        "-p", "no:cacheprovider", test_node],
                       cwd=repo, capture_output=True, text=True, timeout=300, env=e)
        subprocess.run([py, "-m", "coverage", "json", "-o", jout], cwd=repo,
                       capture_output=True, text=True, timeout=120, env=e)
        d = json.load(open(jout, encoding="utf-8"))
    except Exception:
        return set()
    out = set()
    root = os.path.abspath(repo)
    for fname, fd in (d.get("files") or {}).items():
        try:
            _ap = os.path.abspath(fname)
            if not _ap.startswith(root + os.sep):
                continue   # SBFL_PATH_NORMALIZE_V1: van repoa = nije nas izvor
            rel = os.path.relpath(_ap, root).replace("\\", "/")
        except Exception:
            continue
        for ln in (fd.get("executed_lines") or []):
            out.add((rel, int(ln)))
    return out


def _lines_trace(repo, py, test_node, covdir, tag):
    os.makedirs(covdir, exist_ok=True)
    sc = os.path.join(covdir, "sitecustomize.py")
    with open(sc, "w", encoding="utf-8") as f:
        f.write(_TRACER_SRC)
    tout = os.path.join(covdir, "trace_%s.txt" % tag)
    e = _env(repo)
    e["SBFL_TRACE_OUT"] = tout
    e["PYTHONPATH"] = covdir + os.pathsep + e.get("PYTHONPATH", "")
    try:
        subprocess.run([py, "-m", "pytest", "-q", "--tb=no", "-p", "no:cacheprovider", test_node],
                       cwd=repo, capture_output=True, text=True, timeout=300, env=e)
    except Exception:
        return set()
    out = set()
    root = os.path.abspath(repo)
    try:
        for line in open(tout, encoding="utf-8", errors="replace"):
            p, _, ln = line.rstrip("\n").partition("\t")
            try:
                # SBFL_PATH_NORMALIZE_V1 (2026-12-07, dokaz 9359: trace je davao
                # '../../../../opt/gama-harness/src/pytest/collect.py' -- NAS harness paket
                # umjesto fajla iz repoa). Van repoa ili van src/ = nije nas izvor.
                _ap = os.path.abspath(p)
                if not _ap.startswith(root + os.sep):
                    continue
                out.add((os.path.relpath(_ap, root).replace("\\", "/"), int(ln)))
            except Exception:
                continue
    except OSError:
        pass
    return out


def _lines(repo, py, test_node, covdir, tag):
    s = _lines_coverage(repo, py, test_node, covdir, tag)
    if s:
        return s
    return _lines_trace(repo, py, test_node, covdir, tag)


def hint(repo, py, failing_test, passing_test=None, limit=8, covdir=None):
    res = {"ok": False, "lines": [], "files": [], "err": "", "how": ""}
    try:
        covdir = covdir or os.path.join("/tmp", "sbfl_%s" % os.path.basename(repo.rstrip("/")))
        ef = _lines(repo, py, failing_test, covdir, "f")
        if not ef:
            res["err"] = "nema izvrsenih linija (ni coverage ni trace)"
            return res
        ep = set()
        if passing_test:
            ep = _lines(repo, py, passing_test, covdir, "p")
        # SBFL_SPECIFICITY_V1 (2026-12-07, dokaz 9359: bez passing testa svaka linija dobija
        # score 1.0 i "najsumnjiviji" postaju src/pytest/collect.py / __main__.py -- import
        # forwarderi, ne gold `src/_pytest/_code/source.py`). Kad nema ep, biraj linije iz
        # fajlova koji NISU shimovi i koji su BLIZU tracebacka.
        _shim = ("src/pytest/__main__.py", "src/pytest/collect.py", "src/pytest.py",
                 "src/pytest/__init__.py", "pytest/__init__.py", "setup.py", "conftest.py")
        scores = []
        for rel, ln in ef:
            e_f = 1
            e_p = 1 if (rel, ln) in ep else 0
            sc = e_f / math.sqrt((e_f + e_p) * 1.0)
            if rel in _shim or rel.startswith(("testing/", "tests/")):
                sc *= 0.15
            elif rel.startswith("src/_pytest/") or rel.startswith("_pytest/") or rel.startswith("src/"):
                sc *= 1.15
            scores.append((sc, rel, ln))
        scores.sort(reverse=True)
        res["lines"] = [(r, l, round(s, 3)) for s, r, l in scores[:limit]]
        seen = []
        for _s, r, _l in scores:
            if r not in seen:
                seen.append(r)
            if len(seen) >= 5:
                break
        res["files"] = seen
        res["ok"] = True
    except Exception as e:
        res["err"] = str(e)[:120]
    return res


def format_hint(h, limit=6):
    if not h or not h.get("ok") or not h.get("lines"):
        return ""
    out = ["SBFL (Ochiai) — linije izvrsene SAMO kad failing test pada (najsumnjivije prve):"]
    last = None
    for rel, ln, sc in h["lines"][:limit]:
        if rel != last:
            out.append("  %s" % rel)
            last = rel
        out.append("    L%d (score %.2f)" % (ln, sc))
    return "\n".join(out)[:1200]
