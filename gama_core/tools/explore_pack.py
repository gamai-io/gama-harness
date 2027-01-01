"""Extracted from gama_harness (gama_explore_pack); live harness context resolved at call time."""


def explore_pack(harness, text, proj, max_chars=2600):
    """EXPLORE_PACK_V1 (2026-12-03): deterministic "explore" before the first edit.

    Parts (each in its own try, fail-open): (1) repro snippet from the issue, (2) test files
    for the top-3 localized modules, (3) test names, (4) body of the most relevant test.
    Goal: the agent reads the TEST before changing code (measured: opencode 100 %, us 34 %).
    """
    h = harness
    _re = h._re
    _tests_for_path = h._tests_for_path
    log = h.log
    os = h.os
    re = h.re
    time = h.time
    _parts = []
    _txt = str(text or "")
    try:
        _sn = _re.findall(r"```(?:python|py)?\n(.*?)```", _txt, _re.S)
        if _sn:
            _first = "\n".join(_sn[0].strip().splitlines()[:14])
            if _first.strip():
                _parts.append("REPRO IZ ISSUE-A (pokreni prvo; mora pasti):\n" + _first[:700])
    except Exception:
        pass
    _cands = []
    try:
        from locate_api import locate as _loc
        # EXPLORE_BUDGET_V1 (2026-12-13, measured: _explore_pack on workspace took
        try:
            _exp_to = float(os.environ.get("GAMA_EXPLORE_TIMEOUT", "6") or 6)
        except Exception:
            _exp_to = 6.0
        import concurrent.futures as _cfx
        _ex = _cfx.ThreadPoolExecutor(max_workers=1)
        try:
            _r = _ex.submit(_loc, proj, _txt).result(timeout=_exp_to) or {}
        except _cfx.TimeoutError:
            log("EXPLORE_BUDGET_V1: locate prekinut poslije %.0fs" % _exp_to, "warn")
            _r = {}
        finally:
            _ex.shutdown(wait=False)
        for _c in (_r.get("candidates") or [])[:4]:
            _f = str(_c.get("file") or "")
            if _f.endswith(".py") and "test" not in os.path.basename(_f):
                _cands.append(os.path.join(proj, _f))
    except Exception:
        pass
    _tests = []
    _ep_t0 = time.time()
    for _cand in _cands[:3]:
        if (time.time() - _ep_t0) > 4.0:  # EXPLORE_BUDGET_V1
            log("EXPLORE_BUDGET_V1: preskocen ostatak (testovi za module)", "warn")
            break
        try:
            for _tt in _tests_for_path(proj, _cand, limit=1):
                if _tt not in _tests:
                    _tests.append(_tt)
        except Exception:
            continue
    if _tests:
        _parts.append("TEST FAJLOVI ZA IZMIJENJENE MODULE: " + ", ".join(_tests[:3]))
        try:
            _src = open(os.path.join(proj, _tests[0]), encoding="utf-8", errors="replace").read()
            _names = _re.findall(r"^\s*(?:async\s+)?def\s+(test_\w+)", _src, re.M)[:10]
            if _names:
                _parts.append("TESTOVI: " + ", ".join(_names[:6]))
            _best = ""
            _low = _txt.lower()
            for _n in _names:
                _kw = [w for w in _re.findall(r"[a-z]{4,}", _n) if w in _low]
                if _kw and (not _best or len(_kw) > len(_best.split())):
                    _best = _n if not _kw else _n
            _target = _best or (_names[0] if _names else "")
            if _target:
                _m2 = _re.search(r"^\s*(?:async\s+)?def\s+%s\b" % _re.escape(_target), _src, re.M)
                if _m2:
                    _i = _src[:_m2.start()].count("\n")
                    _parts.append("TEST KOJI NAJVIse ODGOVARA ISSUE-U:\n"
                                  + "\n".join(_src.splitlines()[_i:_i + 22])[:900])
        except Exception:
            pass
    if not _parts:
        return ""
    _blk = ("EXPLORE PACK (deterministicki; procitaj prije prve izmjene):\n\n" + "\n\n".join(_parts))[:max_chars]
    return _blk if len(_blk) > 80 else ""


