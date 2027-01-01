"""Extracted from gama_harness (_is_owner_token) into gama_core.security.is_owner_token; live harness context resolved at call time."""


def _is_owner_token(harness, tok):
    """MEM_SCOPE_OWNER_V1: GAMA_OWNER_TOKEN or a token with admin scope in tokens.json."""
    h = harness
    _owner_token_ok = h._owner_token_ok
    _token_scope_ok = h._token_scope_ok
    try:
        _t = str(tok or "")
        if not _t:
            return False
        if _owner_token_ok(_t):
            return True
        try:
            if _token_scope_ok(_t, "admin"):
                return True
        except Exception:
            pass
        try:
            import gama_auth as _ga
            _r = _ga.check(_t, "admin")
            return bool((_r or {}).get("ok"))
        except Exception:
            return False
    except Exception:
        return False

