"""Extracted from gama_harness (_eph_can_access_sub) into gama_core.sessions.eph_can_access_sub; live harness context resolved at call time."""


def _eph_can_access_sub(harness, sid, token):
    """SUBAGENT_ACCESS_V1: ephemeral device token bound to the parent can view its child session."""
    h = harness
    _eph_token = h._eph_token
    _sub_parent_of = h._sub_parent_of
    try:
        _er = _eph_token(token)
        if _er is None:
            return False
        _ps = str(_er.get("sid") or "")
        return bool(_ps) and str(_ps) == _sub_parent_of(sid)
    except Exception:
        return False

