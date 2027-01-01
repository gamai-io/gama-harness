"""Extracted from gama_harness (_sess_claim_new) into gama_core.sessions.sess_claim_new; live harness context resolved at call time."""


def _sess_claim_new(harness, sid, token):
    """Claim ownership only for a brand-new/empty session; never hijack existing unowned session."""
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    _eph_token = h._eph_token
    _sess_isolation_on = h._sess_isolation_on
    _sess_owner_claim = h._sess_owner_claim
    _sess_owner_ok = h._sess_owner_ok
    _token_admin_ok = h._token_admin_ok
    try:
        if not _sess_isolation_on():
            return True
        _sid = str(sid or "")
        if not _sid:
            return True
        if _token_admin_ok(token):
            return True
        _er = _eph_token(token)
        if _er is not None:
            if not str(_er.get("sid") or "") or str(_er.get("sid") or "") == _sid:
                return True
            return False
        _o = _sess_owner_ok(_sid, token)
        if _o is True:
            return True
        if _o is False:
            return False
        with SESSIONS_LOCK:
            _has = bool(SESSIONS.get(_sid))
        if _has:
            return False
        _sess_owner_claim(_sid, token)
        return True
    except Exception:
        return False

