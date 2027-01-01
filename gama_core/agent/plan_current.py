"""Extracted from gama_harness (_plan_current) into gama_core.agent.plan_current; live harness context resolved at call time."""


def _plan_current(harness, sid=""):
    """PLAN_APPROVAL_V1: latest plan artifact recorded for a session."""
    h = harness
    _PLAN_BY_SID = h._PLAN_BY_SID
    _PLAN_BY_SID_LOCK = h._PLAN_BY_SID_LOCK
    try:
        with _PLAN_BY_SID_LOCK:
            _r = _PLAN_BY_SID.get(str(sid or "")[:120])
            return dict(_r) if isinstance(_r, dict) else None
    except Exception:
        return None

