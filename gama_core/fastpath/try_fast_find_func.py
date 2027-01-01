"""Extracted from gama_harness (try_fast_find_func) into gama_core.fastpath.try_fast_find_func; live harness context resolved at call time."""


def try_fast_find_func(harness, text):
    """FIND_FUNC_FP_V1: 'nadji u grafu koda funkciju X' -> direktan pogodak def/class X."""
    h = harness
    _fastpath_off = h._fastpath_off
    _re = h._re
    os = h.os
    if _fastpath_off():
        return None
    try:
        _t = str(text or "")
        _m = _re.search(r"funkcij\w*\s+`?([A-Za-z_][A-Za-z0-9_]{2,})`?", _t, _re.I)
        if not _m:
            return None
        if not _re.search(r"graf|kod|code|repo|definic", _t, _re.I):
            return None
        _name = _m.group(1)
        _hits = []
        for _fn in sorted(os.listdir("workspace")):
            if not _fn.endswith(".py"):
                continue
            _p = os.path.join("workspace", _fn)
            try:
                _txt = open(_p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            for _mm in _re.finditer(r"^\s*(?:async\s+)?(?:def|class)\s+%s\b" % _re.escape(_name),
                                    _txt, _re.M):
                _hits.append("%s:%d" % (_fn, _txt.count("\n", 0, _mm.start()) + 1))
                if len(_hits) >= 5:
                    break
            if len(_hits) >= 5:
                break
        if not _hits:
            return None
        return {"ok": True,
                "say": "Funkcija `%s` u grafu koda: %s" % (_name, ", ".join(_hits)),
                "steps": 1, "fastpath": "find_func",
                "trajectory": [{"tool": "fs_grep", "args": {"pattern": "def %s" % _name}, "ok": True}]}
    except Exception:
        return None

