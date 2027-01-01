"""Extracted from gama_harness (_scope_text_for) into gama_core.tools.scope_text_for; live harness context resolved at call time."""


def _scope_text_for(harness, sid=""):
    """SCOPE_TEXT_BY_SID_V1: task text for given sid; never someone else's (proof: DE task got
    'zadatak: en.txt' because fallback was _CUR_TEXT_LAST from previous request)."""
    h = harness
    _CUR_TEXT_BY_SID = h._CUR_TEXT_BY_SID
    _CUR_TEXT_LAST = h._CUR_TEXT_LAST
    time = h.time
    try:
        _s = str(sid or "")
        if _s:
            _rec = _CUR_TEXT_BY_SID.get(_s)
            if _rec and (time.time() - float(_rec[1])) < 300:
                return str(_rec[0])
        _last = _CUR_TEXT_LAST
        if _last and (time.time() - float(_last[1])) < 30 and (not _s or str(_last[2]) == _s):
            return str(_last[0])
    except Exception:
        pass
    return ""

