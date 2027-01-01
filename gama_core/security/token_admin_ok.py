"""Extracted from gama_harness (_token_admin_ok) into gama_core.security.token_admin_ok; live harness context resolved at call time."""


def _token_admin_ok(harness, tok=None):
    """TOKEN_ADMIN_V1: owner/admin token (za privilegovane rute i alate)."""
    h = harness
    CONFIG = h.CONFIG
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _hmac_eq = h._hmac_eq
    _token_scope_ok = h._token_scope_ok
    os = h.os
    try:
        _t = str(tok if tok is not None else (_CUR_TOKEN_V.get() or ""))
        if not _t:
            return False
        if _token_scope_ok(_t, "admin"):
            return True
        for _e in (CONFIG.get("token"), os.environ.get("GAMA_HARNESS_TOKEN"),
                   os.environ.get("HARNESS_TOKEN")):
            if _e and _hmac_eq(_t, str(_e)):
                return True
        return False
    except Exception:
        return False

