"""Extracted from gama_harness (_fc_sid) into gama_core.runtime.fc_sid; live harness context resolved at call time."""


def _fc_sid(harness, sid=None):
    """SWARM_FILE_CONFLICT_V1: current sid (ContextVar before thread-local)."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _cur_sid_any = h._cur_sid_any
    _cur_sid_now = h._cur_sid_now
    try:
        if sid:
            return str(sid)
    except Exception:
        pass
    try:
        _v = _CUR_SID_V.get()
        if _v:
            return str(_v)
    except Exception:
        pass
    try:
        _n = _cur_sid_now()
        if _n:
            return str(_n)
    except Exception:
        pass
    try:
        return str(_cur_sid_any() or "")
    except Exception:
        return ""

