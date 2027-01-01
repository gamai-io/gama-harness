"""Extracted from gama_harness (_set_cur_text) into gama_core.runtime.set_cur_text; live harness context resolved at call time."""


def _set_cur_text(harness, text):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TEXT_BY_SID = h._CUR_TEXT_BY_SID
    _CUR_TEXT_LAST = h._CUR_TEXT_LAST
    _CUR_TEXT_V = h._CUR_TEXT_V
    time = h.time
    try:
        _t = str(text or "")
        _CUR_TEXT_V.set(_t)
        try:
            _s = str(_CUR_SID_V.get() or "")
        except Exception:
            _s = ""
        _CUR_TEXT_LAST[0] = _t
        _CUR_TEXT_LAST[1] = time.time()
        _CUR_TEXT_LAST[2] = _s
        try:
            if _s:
                _CUR_TEXT_BY_SID[_s] = (_t, time.time())
                if len(_CUR_TEXT_BY_SID) > 500:
                    for _k in sorted(_CUR_TEXT_BY_SID, key=lambda k: _CUR_TEXT_BY_SID[k][1])[:200]:
                        _CUR_TEXT_BY_SID.pop(_k, None)
        except Exception:
            pass
    except Exception:
        pass

