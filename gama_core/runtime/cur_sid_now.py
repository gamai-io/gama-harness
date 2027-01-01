"""Extracted from gama_harness (_cur_sid_now) into gama_core.runtime.cur_sid_now; live harness context resolved at call time."""


def _cur_sid_now(harness):
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    try:
        _v = getattr(_CUR_SID, "v", None)
    except Exception:
        _v = None
    if not _v:
        try:
            _v = _CUR_SID_V.get()
        except Exception:
            _v = None
    return str(_v) if _v else None

