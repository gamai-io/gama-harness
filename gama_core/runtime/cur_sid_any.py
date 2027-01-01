"""Extracted from gama_harness (_cur_sid_any) into gama_core.runtime.cur_sid_any; live harness context resolved at call time."""


def _cur_sid_any(harness):
    """SID_BIND_V1 (2026-11-16): ContextVar (bound to the request) BEFORE thread-local.
    Thread-local-first ordering could leak the previous request's sid on the same pool thread
    so the session inherited someone else's superadmin grant."""
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    try:
        _v = _CUR_SID_V.get()
        if _v:
            return str(_v)
    except Exception:
        pass
    try:
        _v = getattr(_CUR_SID, "v", None)
        if _v:
            return str(_v)
    except Exception:
        pass
    return ""

