"""Extracted from gama_harness (try_fast_file_count) into gama_core.fastpath.try_fast_file_count; live harness context resolved at call time."""


def try_fast_file_count(harness, text):
    """FILE_COUNT_FAST_V1: "how many lines does file P have" -> exact count without the agent (used to be ~20 s)."""
    h = harness
    _fs_ok = h._fs_ok
    _re = h._re
    log = h.log
    os = h.os
    try:
        t = str(text or "").strip()
        if not (10 <= len(t) <= 200) or "/" not in t:
            return None
        m = _re.match(r"(?i)^\s*koliko\s+(linija|redova|rije[c\u010d]i|bajtova|znakova)\s+"
                      r"(?:ima|je|sadr[z\u017e]i)\s+(?:u\s+)?(?:fajl\w*\s+)?(\S+)\s*[?!.]?\s*$", t)
        if not m:
            return None
        _unit, _p = m.group(1).lower(), m.group(2).strip("`\"'")
        _p = _fs_ok(_p, create=False)
        if not _p or not os.path.isfile(_p):
            return {"ok": True, "engine": "file_io", "fastpath": "file_count", "steps": 1,
                    "say": "File `%s` does not exist (checked on disk)." % m.group(2),
                    "trajectory": [{"tool": "fs_read", "args": {"path": m.group(2)}, "ok": True}]}
        with open(_p, "rb") as _f:
            _raw = _f.read()
        _txt = _raw.decode("utf-8", "replace")
        if _unit in ("linija", "redova"):
            _n = _txt.count("\n") if _txt.endswith("\n") else (_txt.count("\n") + (1 if _txt else 0))
            _lbl = "linija"
        elif _unit in ("rije", "riječi", "rijeci"):
            _n, _lbl = len(_txt.split()), "riječi"
        elif _unit in ("bajtova",):
            _n, _lbl = len(_raw), "bajtova"
        else:
            _n, _lbl = len(_txt), "znakova"
        # PLURAL_BS_V1: 1 linija, 2-4 linije, 5+ linija
        _pl = _lbl
        if _n % 10 == 1 and _n % 100 != 11:
            _pl = {"linija": "liniju", "riječi": "riječ", "bajtova": "bajt", "znakova": "znak"}.get(_lbl, _lbl)
        elif 2 <= _n % 10 <= 4 and not (12 <= _n % 100 <= 14):
            _pl = {"linija": "linije", "riječi": "riječi", "bajtova": "bajta", "znakova": "znaka"}.get(_lbl, _lbl)
        log("FILE_COUNT_FAST_V1 %s %s=%d" % (_p, _lbl, _n))
        return {"ok": True, "engine": "file_io", "fastpath": "file_count", "steps": 1, "verified": True,
                "say": "File `%s` has **%d %s** (verified by reading from disk)." % (_p, _n, _pl),
                "trajectory": [{"tool": "fs_read", "args": {"path": _p}, "ok": True}]}
    except Exception:
        return None

