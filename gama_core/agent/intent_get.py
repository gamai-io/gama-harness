"""Extracted from gama_harness (_intent_get) into gama_core.agent.intent_get; live harness context resolved at call time."""


def _intent_get(harness, sid=None):
    h = harness
    _INTENT_BY_SID = h._INTENT_BY_SID
    _INTENT_TLS = h._INTENT_TLS
    try:
        _p = getattr(_INTENT_TLS, "plan", None)
        if _p:
            return _p
        if sid:
            return _INTENT_BY_SID.get(str(sid)[:80])
        return None
    except Exception:
        return None

