"""Extracted from gama_harness (try_fast_log_analysis) into gama_core.fastpath.try_fast_log_analysis; live harness context resolved at call time."""


def try_fast_log_analysis(harness, text):
    h = harness
    _fastpath_explicit_off = h._fastpath_explicit_off
    _re = h._re
    os = h.os
    time = h.time
    if _fastpath_explicit_off():
        return None
    """GENERAL_LOG_FAST_V1 (2026-10-22): count of ERROR lines, top E#### and one request_id."""
    t = str(text or "")
    if len(t) > 800:
        return None
    tl = t.lower()
    if ".log" not in tl or "error" not in tl or not ("request_id" in tl or "e####" in tl):
        return None
    _logs = _re.findall(r'(/[^\s,;:`"\'()]+\.log)', t)
    if not _logs or not os.path.isfile(_logs[0]):
        return None
    try:
        from collections import Counter
        _c = Counter()
        _n = 0
        _rid = ""
        _t0 = time.time()
        with open(_logs[0], "r", encoding="utf-8", errors="replace") as _f:
            for _ln in _f:
                if "ERROR" in _ln:
                    _n += 1
                    _ec = _re.findall(r'\bE\d{4}\b', _ln)
                    if _ec:
                        _c[_ec[0]] += 1
                    if not _rid:
                        _m = _re.search(r'\breq-[0-9a-f]{8}\b', _ln)
                        if _m:
                            _rid = _m.group(0)
        if not _n or not _c:
            return None
        _top, _k = _c.most_common(1)[0]
        _say = ("Ukupno ERROR linija: %d. Najvise se javlja %s, %d puta. Primjer request_id: %s."
                % (_n, _top, _k, _rid or "(nema)"))
        return {"ok": True, "say": _say, "steps": 1, "engine": "fast", "fastpath": "log_analysis",
                "counts": {"errors": _n, "top_code": _top, "top_count": _k, "request_id": _rid},
                "ms": int((time.time() - _t0) * 1000)}
    except Exception:
        return None

