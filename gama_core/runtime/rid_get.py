"""Extracted from gama_harness (_rid_get) into gama_core.runtime.rid_get; live harness context resolved at call time."""


def _rid_get(harness, sid):
    h = harness
    _RID_BY_SID = h._RID_BY_SID
    _RID_LOCK = h._RID_LOCK
    try:
        with _RID_LOCK:
            return str(_RID_BY_SID.get(str(sid or "")[:80]) or "")
    except Exception:
        return ""

