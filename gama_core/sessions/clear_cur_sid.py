"""Extracted from gama_harness (_clear_cur_sid) into gama_core.sessions.clear_cur_sid; live harness context resolved at call time."""


def _clear_cur_sid(harness):
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    try:
        _CUR_SID.v = None
    except Exception:
        pass
    try:
        _CUR_SID_V.set("")
    except Exception:
        pass

