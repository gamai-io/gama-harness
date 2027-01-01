"""Extracted from gama_harness (_sess_can_access) into gama_core.sessions.sess_can_access; live harness context resolved at call time."""


def _sess_can_access(harness, sid, token, is_loopback=False):
    """SESS_CAN_ACCESS_V1: owner, admin/owner token, or loopback; no owner outside loopback -> deny."""
    h = harness
    _eph_can_access_sub = h._eph_can_access_sub
    _eph_token = h._eph_token
    _sess_owner_ok = h._sess_owner_ok
    _token_admin_ok = h._token_admin_ok
    try:
        _sid = str(sid or "")
        if not _sid:
            return True
        if _token_admin_ok(token):
            return True
        _er = _eph_token(token)
        if _er is not None and str(_er.get("sid") or "") == _sid:
            return True
        if _eph_can_access_sub(_sid, token):
            return True
        _o = _sess_owner_ok(_sid, token)
        if _o is True:
            return True
        if _o is False:
            return False
        return bool(is_loopback)
    except Exception:
        return False

