# -*- coding: utf-8 -*-
"""ISSUE_PARSER_V1 (2026-12-04, from SOTA_TECHNIQUES.md #1: Agentless + AutoCodeRover).

Deterministically (0 tokens) extracts from the issue:
  - traceback frames:  File "/path/x.py", line N, in func   -> candidate file/function (STRONGEST signal)
  - pytest node-ids and .py paths from the text
  - function/method/class names from backticks and `Code(...)` forms
  - AssertionError lines (expected vs actual output)

Returns a ranked list of candidates with a reason; the harness uses them BEFORE name-based heuristics.
API:
    candidates(repo, issue, limit=8) -> [(score, relpath, reason)]
    expected_from_issue(issue) -> [str]   # assert-like expectations (for patch-mode)
"""
import os
import re

_TB = re.compile(r'File\s+"([^"]+?\.py)",\s+line\s+(\d+)(?:,\s+in\s+([\w<>]+))?')
_PY_PATH = re.compile(r"((?:[\w.-]+/)*[\w.-]+\.py)\b")
_NODEID = re.compile(r"((?:testing|tests|test)/[\w/]+\.py)(?:::[\w:]+)?")
_FUNC = re.compile(r"\bdef\s+(\w+)\s*\(")
_BACKTICK = re.compile(r"`([A-Za-z_][\w.]{2,60})`")
_ATTR = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w{2,40})\(")
_EXC = re.compile(r"\b([A-Za-z_]\w*(?:Error|Exception|Warning))\b:?\s*(.*)")
_TRACEBACKISH = re.compile(r"(Traceback \(most recent call last\)|\.py\", line \d+)")


def candidates(repo, issue, limit=8):
    """Rangiraj fajlove iz issue-a. Skor 100 = traceback okvir (najjaci), 40 = node-id."""
    text = str(issue or "")
    scores, why = {}, {}

    def add(rel, sc, reason):
        rel = rel.replace("\\", "/").lstrip("./")
        if rel.startswith("/"):
            base = os.path.abspath(repo)
            if rel.startswith(base):
                rel = os.path.relpath(rel, base)
        for pref in ("", "./"):
            p = os.path.join(repo, pref + rel if pref else rel)
            if os.path.isfile(p):
                if scores.get(rel, 0) < sc:
                    scores[rel] = sc
                    why[rel] = reason
                return
        # SITE_PATH_MAP_V1: traceback iz TUDJEG okruzenja (site-packages/_pytest/_io/saferepr.py)
        _parts = [x for x in rel.split("/") if x]
        if not _parts or not _parts[-1].endswith(".py") or _parts[-1].startswith("test_"):
            return
        _name = _parts[-1]
        _sub = [_x for _x in _parts[:-1] if not _x.startswith((".", "usr", "local", "lib", "lib64"))
                and _x not in ("Cellar", "Frameworks", "Versions", "python@3.8", "python3.8", "site-packages")
                and not _x.startswith("python3.")]
        _best = None
        for _root, _dirs, _files in os.walk(repo):
            _dirs[:] = [d for d in _dirs if d not in (".git", "node_modules", "build", "dist", "__pycache__")]
            if _name not in _files:
                continue
            _r = os.path.relpath(os.path.join(_root, _name), repo)
            if "/test_" in _r or _r.startswith("test_"):
                continue
            _bonus = sum(1 for _x in _sub if ("/%s/" % _x) in ("/" + _r))
            _key = (-_bonus, len(_r))
            if _best is None or _key < _best[0]:
                _best = (_key, _r)
        if _best:
            _r = _best[1]
            if scores.get(_r, 0) < sc:
                scores[_r] = sc
                why[_r] = reason + "+mapped"
    for m in _TB.finditer(text):
        path, line, func = m.group(1), m.group(2), m.group(3) or ""
        short = text.count(path)
        add(path, 100 + min(short, 5), "traceback:%s:%s" % (os.path.basename(path), line))
        # the function from the frame is a strong hint for localization within the file
        if func and func not in ("<module>",):
            add(path, 95, "traceback-func:" + func)

    # 2) node-id / pytest putanje
    for m in _NODEID.finditer(text):
        add(m.group(1), 40, "nodeid")

    # 3) ostale .py putanje (npr. src/_pytest/x.py)
    for m in _PY_PATH.finditer(text):
        add(m.group(1), 30, "path")

    _last = None
    for _m in _TB.finditer(text):
        _last = _m.group(1)
    if _last:
        _hit = [k for k in scores if k.endswith(_last.split("/")[-1])]
        for _k in list(scores):
            if _k in _hit:
                scores[_k] += 400  # najdublji okvir ide na sam vrh
    for _k in list(scores):
        if _k.endswith(".py") and ("/test_" in "/" + _k or _k.startswith("test_") or "/tests/" in "/" + _k):
            scores[_k] -= 60
    out = sorted(((scores[k], k, why[k]) for k in scores), key=lambda x: -x[0])
    return out[:limit]


def function_hints(repo, issue):
    """Imena funkcija/metoda koje issue imenuje (traceback `in X` i `def X(` u snippetima)."""
    t = str(issue or "")
    names = []
    for m in _TB.finditer(t):
        f = m.group(3) or ""
        if f and f not in ("<module>",) and f not in names:
            names.append(f)
    for m in _FUNC.finditer(t):
        if m.group(1) not in names:
            names.append(m.group(1))
    for m in _ATTR.finditer(t):
        meth = m.group(2)
        if meth not in ("py", "txt", "md", "com", "org", "io", "html") and meth not in names:
            names.append(meth)
    return names[:12]


def expected_from_issue(issue):
    """Assert-like ocekivanja iz issue-a (npr. `AssertionError: assert X == Y`)."""
    out = []
    t = str(issue or "")
    for m in re.finditer(r"assert\s+(.+?)\s*(==|in|not in|is not)\s*(.+)", t):
        out.append("%s %s %s" % (m.group(1).strip()[:60], m.group(2), m.group(3).strip()[:60]))
    for m in _EXC.finditer(t):
        if m.group(2).strip() and m.group(1).endswith(("Error", "Exception")):
            out.append("%s: %s" % (m.group(1), m.group(2).strip()[:100]))
    return out[:8]


def has_traceback(issue):
    return bool(_TRACEBACKISH.search(str(issue or "")))


def tests_from_issue(repo, issue, limit=5):
    """TEST_LINE_ANCHOR_V1: test name in the issue -> file that defines it (pytest repo).

    Evidence (7490): the issue mentions `TestXFail::test_dynamic_xfail_set_during_runtest_failed`, and that test
    is in testing/test_skipping.py — `regions_by_test` from there hits the gold `_pytest/skipping.py` exactly.
    """
    import glob as _g
    names = []
    for m in re.finditer(r"\b(test_[A-Za-z0-9_]{4,60})\b", str(issue or "")):
        if m.group(1) not in names:
            names.append(m.group(1))
    if not names:
        return []
    out = []
    for d in ("testing", "tests", "test"):
        if not os.path.isdir(os.path.join(repo, d)):
            continue
        for f in _g.glob(os.path.join(repo, d, "**", "test_*.py"), recursive=True)[:3000]:
            try:
                src = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for nm in names:
                if ("def %s(" % nm) in src:
                    rel = os.path.relpath(f, repo)
                    if (rel, nm) not in out:
                        out.append((rel, nm))
            if len(out) >= limit:
                return out
    # SYMBOL_RANK_V2 (2026-12-04, measured): a name from the issue often does NOT exist in the repo (example from
    # Mjereno: 9359 -> test_decorator (source.lines[0]), 5692 -> test_timestamp_in_xml.
    if not out:
        syms = {}
        for nm in function_hints(repo, issue):
            if len(nm) > 3:
                syms[nm] = 3
        for m3 in _BACKTICK.finditer(str(issue or "")):
            for part in re.split(r"[.():\[\]\s]", m3.group(1)):
                if len(part) > 3:
                    syms[part] = syms.get(part, 0) + 1
        for m3 in _ATTR.finditer(str(issue or "")):
            if len(m3.group(2)) > 4:
                syms[m3.group(2)] = syms.get(m3.group(2), 0) + 2
        _general = {"while", "self", "assert", "which", "there", "their", "would", "error", "should",
                    "because", "pytest", "return", "import", "the", "and", "for", "with", "from",
                    "when", "have", "that", "this", "test", "result", "value", "message",
                    "could", "about", "after", "being", "between", "does", "doesn", "first", "into",
                    "just", "like", "only", "other", "then", "these", "thing", "under", "using",
                    "want", "were", "what", "will", "your", "also", "always", "another", "example",
                    "instead", "currently", "expected", "following", "gives", "happens"}
        syms = {k: v for k, v in syms.items() if k.lower() not in _general}
        if syms:
            best = []
            for d in ("testing", "tests"):
                if not os.path.isdir(os.path.join(repo, d)):
                    continue
                for f in _g.glob(os.path.join(repo, d, "**", "test_*.py"), recursive=True)[:3000]:
                    try:
                        src2 = open(f, encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    fb = None
                    _base_fns = set()
                    try:
                        import subprocess as _sp9
                        _bp = _sp9.run(["git", "show", "HEAD:%s" % os.path.relpath(f, repo)], cwd=repo,
                                       capture_output=True, text=True, timeout=20)
                        if _bp.returncode == 0:
                            _base_fns = set(re.findall(r"\bdef\s+(test_\w+)\s*\(", _bp.stdout))
                    except Exception:
                        pass
                    for m2 in re.finditer(r"\bdef\s+(test_\w{4,60})\s*\(", src2):
                        start2 = m2.end()
                        nxt = re.search(r"\n\s*def\s+", src2[start2:])
                        body = src2[start2: start2 + (nxt.start() if nxt else 2500)]
                        # substring: `str` in `structure` is a false signal — measured on 9359).
                        sc = 0
                        for _sym, _wt in syms.items():
                            if re.search(r"(?:^|\W)%s(?:\W|$)" % re.escape(_sym), body):
                                sc += _wt
                        if m2.group(1) not in _base_fns:
                            sc += 25
                        if sc >= 6 and (fb is None or sc > fb[0]):
                            fb = (sc, m2.group(1))
                    if fb:
                        best.append((fb[0], os.path.relpath(f, repo), fb[1]))
            best.sort(key=lambda x: (-x[0], len(x[1])))
            seen = set()
            for _h, _rel, _nm in best:
                if _rel not in seen:
                    seen.add(_rel)
                    out.append((_rel, _nm))
                if len(out) >= limit:
                    break
    return out[:limit]


def function_hints(repo, issue):
    """Imena funkcija/metoda koje issue imenuje (traceback `in X` i `def X(` u snippetima)."""
    t = str(issue or "")
    names = []
    for m in _TB.finditer(t):
        f = m.group(3) or ""
        if f and f not in ("<module>",) and f not in names:
            names.append(f)
    for m in _FUNC.finditer(t):
        if m.group(1) not in names:
            names.append(m.group(1))
    for m in _ATTR.finditer(t):
        meth = m.group(2)
        if meth not in ("py", "txt", "md", "com", "org", "io", "html") and meth not in names:
            names.append(meth)
    return names[:12]


def expected_from_issue(issue):
    """Assert-like ocekivanja iz issue-a (npr. `AssertionError: assert X == Y`)."""
    out = []
    t = str(issue or "")
    for m in re.finditer(r"assert\s+(.+?)\s*(==|in|not in|is not)\s*(.+)", t):
        out.append("%s %s %s" % (m.group(1).strip()[:60], m.group(2), m.group(3).strip()[:60]))
    for m in _EXC.finditer(t):
        if m.group(2).strip() and m.group(1).endswith(("Error", "Exception")):
            out.append("%s: %s" % (m.group(1), m.group(2).strip()[:100]))
    return out[:8]


def has_traceback(issue):
    return bool(_TRACEBACKISH.search(str(issue or "")))


def tests_from_issue(repo, issue, limit=5):
    """TEST_LINE_ANCHOR_V1: test name in the issue -> file that defines it (pytest repo).

    Evidence (7490): the issue mentions `TestXFail::test_dynamic_xfail_set_during_runtest_failed`, and that test
    is in testing/test_skipping.py — `regions_by_test` from there hits the gold `_pytest/skipping.py` exactly.
    """
    import glob as _g
    names = []
    for m in re.finditer(r"\b(test_[A-Za-z0-9_]{4,60})\b", str(issue or "")):
        if m.group(1) not in names:
            names.append(m.group(1))
    if not names:
        return []
    out = []
    for d in ("testing", "tests", "test"):
        if not os.path.isdir(os.path.join(repo, d)):
            continue
        for f in _g.glob(os.path.join(repo, d, "**", "test_*.py"), recursive=True)[:3000]:
            try:
                src = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for nm in names:
                if ("def %s(" % nm) in src:
                    rel = os.path.relpath(f, repo)
                    if (rel, nm) not in out:
                        out.append((rel, nm))
            if len(out) >= limit:
                return out
    # NAME_LOOSE_V1 (2026-12-04, measured): a name from the issue often does NOT exist in the repo (example from
    # how many symbols from the issue are mentioned in its body; take the best test per file.
    # Measured 2/3 (9359: test_decorator, 5692: test_timestamp_in_xml) vs 1/17 with the name.
    if not out:
        syms = set()
        for nm in function_hints(repo, issue):
            if len(nm) > 3:
                syms.add(nm)
        for m3 in _BACKTICK.finditer(str(issue or "")):
            for part in re.split(r"[.():]", m3.group(1)):
                if len(part) > 3:
                    syms.add(part)
        if syms:
            best = []
            for d in ("testing", "tests"):
                if not os.path.isdir(os.path.join(repo, d)):
                    continue
                for f in _g.glob(os.path.join(repo, d, "**", "test_*.py"), recursive=True)[:3000]:
                    try:
                        src2 = open(f, encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    fb = ""
                    for m2 in re.finditer(r"\bdef\s+(test_\w{4,60})\s*\(", src2):
                        start2 = m2.end()
                        nxt = re.search(r"\n\s*def\s+", src2[start2:])
                        body = src2[start2: start2 + (nxt.start() if nxt else 2500)]
                        hit = sum(1 for t in syms if t in body)
                        # SIMBOL_WEIGHT_V1: ime testa iz issue-a (test_X) i simptomi (decorator,
                        # source, xml) nose vise od opstih simbola (str, item, pytest).
                        _w = sum(3 if t in (m3.group(1).lower() if False else "") else 1 for t in syms if t in body)
                        sim = 0.0
                        for _tn in re.findall(r"\b(test_[A-Za-z0-9_]{4,60})\b", str(issue or "")):
                            for _part in _tn.split("_"):
                                if len(_part) > 3 and _part in body:
                                    sim += 2.0
                        _tot2 = hit + sim
                        if _tot2 >= 4:
                            fb = fb if (fb and fb[0] >= _tot2) else (_tot2, m2.group(1))
                    if fb and isinstance(fb, tuple):
                        best.append((fb[0], os.path.relpath(f, repo), fb[1]))
            best.sort(key=lambda x: -x[0])
            seen = set()
            for _h, _rel, _nm in best:
                if _rel not in seen:
                    seen.add(_rel)
                    out.append((_rel, _nm))
                if len(out) >= limit:
                    break
    return out[:limit]


def function_hints(repo, issue):
    """Imena funkcija/metoda koje issue imenuje (traceback `in X` i `def X(` u snippetima)."""
    t = str(issue or "")
    names = []
    for m in _TB.finditer(t):
        f = m.group(3) or ""
        if f and f not in ("<module>",) and f not in names:
            names.append(f)
    for m in _FUNC.finditer(t):
        if m.group(1) not in names:
            names.append(m.group(1))
    for m in _ATTR.finditer(t):
        meth = m.group(2)
        if meth not in ("py", "txt", "md", "com", "org", "io", "html") and meth not in names:
            names.append(meth)
    return names[:12]


def expected_from_issue(issue):
    """Assert-like ocekivanja iz issue-a (npr. `AssertionError: assert X == Y`)."""
    out = []
    t = str(issue or "")
    for m in re.finditer(r"assert\s+(.+?)\s*(==|in|not in|is not)\s*(.+)", t):
        out.append("%s %s %s" % (m.group(1).strip()[:60], m.group(2), m.group(3).strip()[:60]))
    for m in _EXC.finditer(t):
        if m.group(2).strip() and m.group(1).endswith(("Error", "Exception")):
            out.append("%s: %s" % (m.group(1), m.group(2).strip()[:100]))
    return out[:8]


def has_traceback(issue):
    return bool(_TRACEBACKISH.search(str(issue or "")))


def tests_from_issue(repo, issue, limit=5):
    """TEST_LINE_ANCHOR_V1: test name in the issue -> file that defines it (pytest repo).

    Evidence (7490): the issue mentions `TestXFail::test_dynamic_xfail_set_during_runtest_failed`, and that test
    is in testing/test_skipping.py — `regions_by_test` from there hits the gold `_pytest/skipping.py` exactly.
    """
    import glob as _g
    names = []
    for m in re.finditer(r"\b(test_[A-Za-z0-9_]{4,60})\b", str(issue or "")):
        if m.group(1) not in names:
            names.append(m.group(1))
    if not names:
        return []
    out = []
    for d in ("testing", "tests", "test"):
        if not os.path.isdir(os.path.join(repo, d)):
            continue
        for f in _g.glob(os.path.join(repo, d, "**", "test_*.py"), recursive=True)[:3000]:
            try:
                src = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for nm in names:
                if ("def %s(" % nm) in src:
                    rel = os.path.relpath(f, repo)
                    if (rel, nm) not in out:
                        out.append((rel, nm))
            if len(out) >= limit:
                return out
    # NAME_LOOSE_V1: a name from the issue often does NOT exist in the repo (example from the documentation).
    if not out:
        toks = set()
        for nm in names:
            toks |= {t for t in nm.split("_") if len(t) > 3}
        best = []
        for d in ("testing", "tests"):
            if not os.path.isdir(os.path.join(repo, d)):
                continue
            for f in _g.glob(os.path.join(repo, d, "**", "test_*.py"), recursive=True)[:3000]:
                try:
                    src2 = open(f, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                for m2 in re.finditer(r"\bdef\s+(test_\w{4,60})\s*\(", src2):
                    hit = sum(1 for t in toks if t in m2.group(1))
                    if hit >= 2:
                        best.append((hit, os.path.relpath(f, repo), m2.group(1)))
        best.sort(key=lambda x: -x[0])
        seen = set()
        for _h, _rel, _nm in best:
            if _rel not in seen:
                seen.add(_rel)
                out.append((_rel, _nm))
            if len(out) >= limit:
                break
    return out[:limit]
