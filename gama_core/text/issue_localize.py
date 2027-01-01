"""Extracted from gama_harness (gama_issue_localize); live harness context resolved at call time."""


def issue_localize(harness, text, proj, limit=10, max_chars=2200):
    """ISSUE_LOCALIZE_V2 (2026-12-02): exact `file:line` candidates from the issue text.

    Why V2: `rg` does not print the file name when it matches only one file, and a raw grep over all
    words from the issue yields garbage (licenses, tox.ini). So I walk the `.py` files and look for
    DEFINITIONS of symbols (`def X`, `class X`, `X =`) + where the symbol is mentioned in tests.
    Input is only the issue text (no hidden tests) — nothing that would be "cheat".
    """
    h = harness
    _re = h._re
    os = h.os
    try:
        if not proj or not os.path.isdir(proj):
            return ""
        _txt = str(text or "")
        _syms = []
        _stop = {"self", "true", "false", "none", "print", "value", "values", "error", "result",
                 "should", "would", "could", "which", "there", "their", "about", "after", "before",
                 "because", "python", "pytest", "issue", "expected", "actual", "test", "tests",
                 "return", "import", "class", "def", "str", "int", "list", "dict", "set", "type"}
        # 1) backtick identifikatori: `foo`, `foo()`, `A.b`
        for _m in _re.finditer(r"`([A-Za-z_][\w.]{2,60})(?:\(\))?`", _txt):
            _g = _m.group(1).strip(".")
            if 3 <= len(_g) <= 60 and _g.lower() not in _stop and _g not in _syms:
                _syms.append(_g)
        # 2) pozivi funkcija u tekstu: foo(...)
        for _m in _re.finditer(r"\b([a-z_][a-z0-9_]{2,40})\(\)", _txt):
            _g = _m.group(1)
            if _g.lower() not in _stop and _g not in _syms:
                _syms.append(_g)
        if not _syms:
            return ""
        _syms = _syms[:6]
        _defs, _uses = {}, {}
        _nfiles = 0
        for _root, _dirs, _files in os.walk(proj):
            _dirs[:] = [d for d in _dirs if d not in (".git", "node_modules", "__pycache__", ".tox",
                                                      ".venv", "venv", "build", "dist", "docs", ".mypy_cache")]
            for _f in _files:
                if not _f.endswith(".py"):
                    continue
                _p = os.path.join(_root, _f)
                try:
                    if os.path.getsize(_p) > 500000:
                        continue
                    _src = open(_p, encoding="utf-8", errors="replace").read()
                except Exception:
                    continue
                _nfiles += 1
                _rel = os.path.relpath(_p, proj)
                for _sy in _syms:
                    _defre = _re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+%s\b|^\s*%s\s*=" % (_re.escape(_sy), _re.escape(_sy)))
                    for _i, _ln in enumerate(_src.splitlines(), 1):
                        if _defre.search(_ln):
                            _defs.setdefault(_sy, []).append("%s:%d: %s" % (_rel, _i, _ln.strip()[:120]))
                            break
                    if _sy in _src and ("test" in _rel or "/tests/" in _rel or _rel.startswith("test_")):
                        _uses.setdefault(_sy, []).append("%s" % _rel)
            if _nfiles > 6000:
                break
        if not _defs and not _uses:
            return ""
        _out = ["LOKACIJE IZ ISSUEA (deterministicki; provjeri prije izmjene):"]
        for _sy in _syms:
            for _d in (_defs.get(_sy) or [])[:2]:
                _out.append("- %s  [definicija]" % _d)
            _ut = list(dict.fromkeys(_uses.get(_sy) or []))[:2]
            if _ut:
                _out.append("- %s  [spominje se u testovima: %s]" % (_sy, ", ".join(_ut)))
        if len(_out) == 1:
            return ""
        return ("\n".join(_out))[:max_chars]
    except Exception:
        return ""


