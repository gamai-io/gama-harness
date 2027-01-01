"""Extracted from gama_harness (_sub_parent_of) into gama_core.sessions.sub_parent_of; live harness context resolved at call time."""


def _sub_parent_of(harness, sid):
    """SUBAGENT_ACCESS_V1: parent sid for a sub-... session (for child-tab access checks)."""
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    try:
        if not str(sid or "").startswith("sub-"):
            return ""
        with _ACTIVE_SUBS_LOCK:
            _r = _ACTIVE_SUBS.get(str(sid))
        return str((_r or {}).get("parent_sid") or "")
    except Exception:
        return ""

