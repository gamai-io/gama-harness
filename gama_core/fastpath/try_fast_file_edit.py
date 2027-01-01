"""Extracted from gama_harness (gama_try_fast_file_edit); live harness context resolved at call time."""


def try_fast_file_edit(harness, text):
    """FILE_EDIT_FAST_V1 (2026-11-27): "in file P replace A with B" -> deterministic replacement + verification.

    Before: agent loop ~18 s for a single replacement. Now ~50 ms, with evidence (before/after, replacement count).
    """
    h = harness
    _fs_ok = h._fs_ok
    _re = h._re
    exec_tool = h.exec_tool
    log = h.log
    os = h.os
    try:
        t = str(text or "").strip()
        if not (12 <= len(t) <= 300):
            return None
        m = _re.match(r"(?i)^\s*u\s+fajlu\s+(\S+)\s+(?:zamijeni|zameni|promijeni|replace)\s+"
                      r"[\"']?(.+?)[\"']?\s+(?:sa|s|u|to)\s+[\"']?(.+?)[\"']?\s*[.!]?\s*$", t)
        if not m:
            return None
        _p, _a, _b = m.group(1).strip("`\"'"), m.group(2), m.group(3)
        _a = _re.sub(r"(?i)^\s*(?:liniju|linija|red(?:ak)?|tekst|string|rije[cč]|frazu|fraza|"
                     r"kod|blok|dio)\s*[:\-]?\s*", "", str(_a or "")).strip()
        _p = _fs_ok(_p, create=False)
        if not _p or not os.path.isfile(_p) or os.path.getsize(_p) > 2 * 1024 * 1024:
            return None
        with open(_p, encoding="utf-8", errors="replace") as _f:
            _old = _f.read()
        if _a not in _old:
            log("FILE_EDIT_FILLER_V1: '%s' nije nadjeno u %s -> agent loop" % (str(_a)[:60], _p))
            return None
        _n = _old.count(_a)
        _new = _old.replace(_a, _b)
        try:
            _er = exec_tool("fs_edit", {"path": _p, "old": _a, "new": _b})
        except Exception as _ee:
            _er = {"ok": False, "err": str(_ee)[:160]}
        if not isinstance(_er, dict) or not _er.get("ok"):
            return {"ok": False, "engine": "file_io", "fastpath": "file_edit", "steps": 1,
                    "say": "Izmjena je odbijena: %s" % str((_er or {}).get("err") or _er)[:300],
                    "trajectory": [{"tool": "fs_edit", "args": {"path": _p}, "ok": False}]}
        with open(_p, encoding="utf-8", errors="replace") as _f:
            _back = _f.read()
        _ok = (_back == _new) and (_a not in _back)
        log("FILE_EDIT_FAST_V1 %s zamjena=%d ok=%s" % (_p, _n, _ok))
        return {"ok": bool(_ok), "engine": "file_io", "fastpath": "file_edit", "steps": 1, "verified": bool(_ok),
                "say": ("Zamjena izvršena i provjerena čitanjem fajla.\n\n- **Fajl:** `%s`\n"
                        "- **Zamijenjeno:** %d× `%s` → `%s`\n- **Nova veličina:** %d B"
                        % (_p, _n, _a, _b, len(_back.encode("utf-8")))),
                "trajectory": [{"tool": "fs_edit", "args": {"path": _p, "old": _a, "new": _b}, "ok": bool(_ok)}]}
    except Exception as _fe:
        log("FILE_EDIT_FAST_V1 greska: %s" % str(_fe)[:120])
    return None


