"""Extracted from gama_harness (_sess_guard) into gama_core.sessions.sess_guard; live harness context resolved at call time."""


def _sess_guard(harness, sid, token, write=False):
    """SESS_ISOLATION_V1 fail-closed: owner/admin/eph token; no owner -> deny."""
    h = harness
    _eph_can_access_sub = h._eph_can_access_sub
    _eph_token = h._eph_token
    _sess_isolation_on = h._sess_isolation_on
    _sess_owner_any_cfg = h._sess_owner_any_cfg
    _sess_owner_ok = h._sess_owner_ok
    _token_admin_ok = h._token_admin_ok
    try:
        if not _sess_isolation_on():
            return True
        if not str(sid or ""):
            return True
        if _token_admin_ok(token):
            return True
        _er = _eph_token(token)
        if _er is not None and str(_er.get("sid") or "") == str(sid):
            return True
        if _eph_can_access_sub(sid, token):
            return True
        _o = _sess_owner_ok(sid, token)
        if _o is True:
            return True
        if _o is False:
            return False
        if _sess_owner_any_cfg(sid, token):
            return True
        return False
    except Exception:
        return False

