"""Extracted from gama_harness (try_fast_json_validate) into gama_core.fastpath.try_fast_json_validate; live harness context resolved at call time."""


def try_fast_json_validate(harness, text):
    """JSON_VALIDATE_V1: "is <file>.json valid and where is the error" -> parse + error position."""
    h = harness
    _TL_FAST = h._TL_FAST
    _re = h._re
    json = h.json
    log = h.log
    os = h.os
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if not _re.search(r"(?i)(validan|valid\b|ispravan|sintaks)", _t):
            return None
        if _re.search(r"(?i)(popravi|ispravi|fix|prepravi|uredi)", _t):
            return None
        _paths = [p.rstrip("?.,;:!") for p in _re.findall(r"(/[^\s,;:()\[\]'\"]+\.json)", _t)]
        _paths = [p for p in _paths if os.path.isfile(p)]
        if not _paths:
            return None
        _fp = _paths[0]
        try:
            with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
                json.load(_f)
            _say = "**`%s`** je **validan JSON**." % os.path.basename(_fp)
            _ok = True
            _note = "valid"
        except Exception as _je:
            _msg = str(_je)
            _say = "**`%s`** NIJE validan JSON: `%s`." % (os.path.basename(_fp), _msg[:160])
            _ok = False
            _note = _msg[:120]
        log("JSON_VALIDATE_V1: %s ok=%s" % (os.path.basename(_fp), _ok))
        return {"ok": True, "say": _say, "steps": 1, "engine": "json_validate", "fastpath": "json_validate",
                "verified": True,
                "proof": {"verified": True, "checks": ["json.load"], "edited": [], "note": _note}}
    except Exception as _jve:
        try:
            log("JSON_VALIDATE_V1 greska: %s" % str(_jve)[:100])
        except Exception:
            pass
        return None

