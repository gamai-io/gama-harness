"""Extracted from gama_harness (_get_cur_text_strict) into gama_core.runtime.get_cur_text_strict; live harness context resolved at call time."""


def _get_cur_text_strict(harness):
    """DOC_GATE_CTX_V1: only the real request context (contextvar or sid), no global 'last text' fallback.
    A direct MCP/CLI tool call has no sid -> must not inherit the previous chat's text."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TEXT_BY_SID = h._CUR_TEXT_BY_SID
    _CUR_TEXT_V = h._CUR_TEXT_V
    time = h.time
    try:
        _t = str(_CUR_TEXT_V.get() or "")
        if _t:
            return _t
        _s = str(_CUR_SID_V.get() or "")
        if _s and _s in _CUR_TEXT_BY_SID:
            _tt, _ts = _CUR_TEXT_BY_SID[_s]
            if (time.time() - _ts) < 120:
                return _tt
    except Exception:
        pass
    return ""

