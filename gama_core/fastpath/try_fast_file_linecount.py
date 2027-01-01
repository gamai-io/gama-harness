"""Extracted from gama_harness (gama_try_fast_file_linecount); live harness context resolved at call time."""


def try_fast_file_linecount(harness, text):
    """FILE_LINECOUNT_V1: "how many lines/bytes does <file> have" -> exact numbers (also for an empty file)."""
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    log = h.log
    os = h.os
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if not _re.search(r"(?i)(koliko|broj)\s+(linij|redov|bajt|byte)", _t):
            return None
        _paths = [p.rstrip("?.,;:!") for p in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t)]
        _paths = [p for p in _paths if os.path.isfile(p)]
        if not _paths:
            return None
        _fp = _paths[0]
        _bytes = os.path.getsize(_fp)
        _lines = 0
        try:
            with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
                _lines = sum(1 for _ in _f)
        except Exception:
            _lines = 0
        _say = "**`%s`**: **%d linija**, **%d bajtova**%s" % (
            os.path.basename(_fp), _lines, _bytes,
            (" (prazan fajl)" if _bytes == 0 else ""))
        try:
            if _bytes and _re.search(r"(?i)\b(prva|prvi|first)\b", _t):
                with open(_fp, "r", encoding="utf-8", errors="replace") as _f2:
                    _first = (_f2.readline() or "").rstrip("\n")[:120]
                _say += "\n- Prva linija: `%s`" % _first
            if _bytes and _re.search(r"(?i)\b(zadnja|zadnji|posljednja|last)\b", _t):
                with open(_fp, "r", encoding="utf-8", errors="replace") as _f3:
                    _last = ""
                    for _lnx in _f3:
                        if _lnx.strip():
                            _last = _lnx.rstrip("\n")[:120]
                _say += "\n- Zadnja linija: `%s`" % _last
        except Exception:
            pass
        log("FILE_STATS_V1: %s lines=%d bytes=%d" % (os.path.basename(_fp), _lines, _bytes))
        return {"ok": True, "say": _say, "steps": 1, "engine": "file_stats", "fastpath": "file_stats",
                "verified": True,
                "proof": {"verified": True, "checks": ["line count", "size"], "edited": [],
                          "note": "lines=%d bytes=%d" % (_lines, _bytes)}}
    except Exception as _fse:
        try:
            log("FILE_STATS_V1 greska: %s" % str(_fse)[:100])
        except Exception:
            pass
        return None


