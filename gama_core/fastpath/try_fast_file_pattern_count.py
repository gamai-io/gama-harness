"""Extracted from gama_harness (gama_try_fast_file_pattern_count); live harness context resolved at call time."""


def try_fast_file_pattern_count(harness, text):
    """FILE_PATTERN_COUNT_V1 (2026-11-27): "how many ERROR lines in <file>" / "last ERROR".

    Deterministic (stream, no model): exact count + line number of last match + text.
    Removes the case where prose says "I don't have access to the file" for 20k lines.
    """
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if len(_t) > 700:
            return None
        _paths = [p.rstrip("?.,;:!") for p in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", _t)]
        _paths = [p for p in _paths if os.path.isfile(p)]
        if not _paths:
            return None
        _fp = _paths[0]
        try:
            if os.path.getsize(_fp) > 300_000_000:
                return None
        except Exception:
            return None
        _m = _re.search(r"(?i)\b(error|warn(?:ing)?|fatal|critical|debug|traceback|exception|failed)\b", _t)
        if not _m:
            return None
        _wants_count = bool(_re.search(r"(?i)(koliko|broj|count|ukupno)", _t))
        _wants_last = bool(_re.search(r"(?i)(zadnji|posljednji|last|najnoviji)", _t))
        if not (_wants_count or _wants_last) or not _re.search(r"(?i)(linij|redov|puta|times)", _t):
            return None
        _pat = _m.group(1)
        _cnt, _last_no, _last_txt, _first_no, _first_txt = 0, 0, "", 0, ""
        _t0 = time.time()
        with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
            for _i, _ln in enumerate(_f, 1):
                if _pat.lower() in _ln.lower():
                    _cnt += 1
                    if not _first_no:
                        _first_no, _first_txt = _i, _ln.strip()[:200]
                    _last_no, _last_txt = _i, _ln.strip()[:200]
        _ms = int((time.time() - _t0) * 1000)
        _out = ["**`%s`** — pojam `%s`" % (os.path.basename(_fp), _pat.upper())]
        if _wants_count:
            _out.append("- Ukupno pogodaka: **%d** (od %d linija)" % (_cnt, _i if "_i" in dir() else 0))
        if _wants_last and _cnt:
            _out.append("- Zadnji: **linija %d** — `%s`" % (_last_no, _last_txt[:160]))
        if _cnt and _wants_count:
            _out.append("- Prvi: linija %d — `%s`" % (_first_no, _first_txt[:160]))
        if not _cnt:
            _out.append("- Nema pogodaka za `%s`." % _pat.upper())
        _say = "\n".join(_out)
        log("FILE_PATTERN_COUNT_V1: %s pat=%s n=%d last=%d %dms" % (os.path.basename(_fp), _pat, _cnt, _last_no, _ms))
        return {"ok": True, "say": _say, "steps": 1, "engine": "file_count",
                "fastpath": "file_pattern_count", "files": [_fp],
                "verified": True,
                "proof": {"verified": True, "checks": ["stream count"], "edited": [],
                          "note": "%s=%d last_line=%d %dms" % (_pat, _cnt, _last_no, _ms)}}
    except Exception as _fpe:
        try:
            log("FILE_PATTERN_COUNT_V1 greska: %s" % str(_fpe)[:120])
        except Exception:
            pass
        return None


