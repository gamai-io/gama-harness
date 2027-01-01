"""Extracted from gama_harness (_fastpath_off) into gama_core.runtime.fastpath_off; live harness context resolved at call time."""


def _fastpath_off(harness):
    """PERREQUEST_FASTPATH_V1: per-request gasenje precica (body nofast=true); inace globalno."""
    h = harness
    FASTPATH_OFF = h.FASTPATH_OFF
    _TL_FAST = h._TL_FAST
    _agent_first = h._agent_first
    _external_profile = h._external_profile
    _is_code_task = h._is_code_task
    _re = h._re
    os = h.os
    try:
        if _external_profile():
            return True
    except Exception:
        pass
    v = getattr(_TL_FAST, "off", None)
    if v is not None:
        return bool(v)
    if _agent_first():  # AGENT_FIRST_V1
        try:
            _ct = str(getattr(_TL_FAST, "cur_text", "") or "")
            _tt = _ct.lower()
            if _re.search(r"\b(hc|hcd)\b", _tt) and _re.search(r"(novo|nova|novi|a[z\u017e]urir|changelog|danas)", _tt):
                return FASTPATH_OFF
        except Exception:
            pass
        return True
    # CODETASK_NO_FASTPATH_V1 (2026-11-16): kod zadaci NE idu u precice.
    _ct = str(getattr(_TL_FAST, "cur_text", "") or "")
    try:
        if _is_code_task(_ct):
            return True
    except Exception:
        pass
    try:
        if str(os.environ.get("GAMA_STRICT_ROUTER", "1")).strip().lower() in ("1", "true", "on", "yes"):
            _t = _ct.strip().lower()
            _ok = bool(
                _re.fullmatch(r"[\d\s+\-*/%().,]+", _t)
                or _re.match(r"^(koliko je|izracunaj|sracunaj|koliko iznosi)\b[\d\s+\-*/%().,a-z]{0,60}$", _t)
                or ("pdv" in _t and len(_t) <= 70 and _re.search(r"\d", _t))
                or ((("eur" in _t) or (" km" in _t) or ("km" in _t)) and len(_t) <= 70 and _re.search(r"\d", _t))
                or ("danas" in _t and len(_t) <= 30)
                or (len(_t) <= 60 and _re.search(r"(glavni link|link sistema|ko si|ko je vo[d\u0111]a|identitet|status remote|remote)", _t))
            )
            if not _ok:
                return True
    except Exception:
        pass
    return FASTPATH_OFF

