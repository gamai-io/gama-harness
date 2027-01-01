"""Extracted from gama_harness (_token_scope_ok) into gama_core.security.token_scope_ok; live harness context resolved at call time."""


def _token_scope_ok(harness, tok, scope="read"):
    """TOKEN_SCOPE_V1: env/master/owner token or a tokens.json token with the given scope."""
    h = harness
    CONFIG = h.CONFIG
    _eph_token = h._eph_token
    _hmac_eq = h._hmac_eq
    _oidc_token_ok = h._oidc_token_ok
    _owner_token_ok = h._owner_token_ok
    os = h.os
    try:
        _t = str(tok or "").strip()
        if not _t:
            return False
        if _owner_token_ok(_t):
            return True
        _er = _eph_token(_t)
        if _er is not None:
            return str(scope or "read").lower() in [str(x).lower() for x in (_er.get("scopes") or [])]
        for _e in (CONFIG.get("token"), os.environ.get("GAMA_HARNESS_TOKEN"),
                   os.environ.get("HARNESS_TOKEN"), os.environ.get("GAMA_OWNER_TOKEN")):
            if _e and _hmac_eq(_t, str(_e)):
                return True
        try:
            import gama_auth as _ga
            _r = _ga.check(_t, str(scope or "read"))
            if isinstance(_r, dict) and _r.get("ok"):
                return True
        except Exception:
            pass
        return _oidc_token_ok(_t, scope)
    except Exception:
        return False

