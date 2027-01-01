"""Extracted from gama_harness (_get_cur_text) into gama_core.runtime.get_cur_text; live harness context resolved at call time."""


def _get_cur_text(harness):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TEXT_BY_SID = h._CUR_TEXT_BY_SID
    _CUR_TEXT_LAST = h._CUR_TEXT_LAST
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
        _lt, _lts = _CUR_TEXT_LAST[0], _CUR_TEXT_LAST[1]
        _lsid = _CUR_TEXT_LAST[2] if len(_CUR_TEXT_LAST) > 2 else ""
        if _lt and (time.time() - _lts) < 120 and (not _s or _lsid == _s):
            return _lt
        return ""
    except Exception:
        return ""

