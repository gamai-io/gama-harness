"""Extracted from gama_harness (_owner_token_ok) into gama_core.security.owner_token_ok; live harness context resolved at call time."""


def _owner_token_ok(harness, tok=None):
    """OWNER_FULL_V1: superadmin token (GAMA_OWNER_TOKEN) has the full profile without gates."""
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _hmac_eq = h._hmac_eq
    os = h.os
    try:
        _o = str(os.environ.get("GAMA_OWNER_TOKEN") or "").strip()
        _t = str(tok if tok is not None else (_CUR_TOKEN_V.get() or ""))
        return bool(_o) and bool(_t) and _hmac_eq(_t, _o)
    except Exception:
        return False

